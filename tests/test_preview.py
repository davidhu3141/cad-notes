"""Run with: python -m unittest discover -s tests -v (stdlib only)."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import secrets
import shutil
import socket
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from cad_preview import Recorder
from cad_preview.recorder import atomic_write
from cad_preview.server import read_json, request_service, start, stop


class Vertex:
    def __init__(self, x, y, z):
        self.X, self.Y, self.Z = x, y, z


class MutableShape:
    def __init__(self):
        self.height = 1

    def tessellate(self, tolerance, angular_tolerance):
        return [Vertex(0, 0, 0), Vertex(1, 0, 0), Vertex(0, 1, self.height)], [(0, 1, 2)]


class PreviewTests(unittest.TestCase):
    def setUp(self):
        scratch_root = Path(__file__).resolve().parents[1] / ".cad-preview" / "tests"
        scratch_root.mkdir(parents=True, exist_ok=True)
        # On Windows, Python 3.13's mode=0700 temp directories exclude the
        # workspace sandbox identity. Use a normal directory inside this repo.
        self.root = scratch_root / secrets.token_hex(8)
        self.root.mkdir()
        self.projects = []

    def tearDown(self):
        for project in self.projects:
            stop(project)
        expected = Path(__file__).resolve().parents[1] / ".cad-preview" / "tests"
        assert self.root.resolve().is_relative_to(expected.resolve())
        shutil.rmtree(self.root)

    def project(self, name="project"):
        project = self.root / name
        self.projects.append(project)
        recorder = Recorder("Test")
        recorder.save_step("First", objects={"holder": MutableShape()})
        recorder.write(project / ".cad-preview" / "replay.json")
        return project

    def test_freezes_geometry_and_deduplicates_unchanged_meshes(self):
        shape = MutableShape()
        recorder = Recorder("Snapshot")
        recorder.save_step("First", objects={"holder": shape})
        recorder.save_step("Same", objects={"holder": shape})
        shape.height = 8
        recorder.save_step("Changed", objects={"holder": shape})
        shape.height = 99
        path = recorder.write(self.root / "replay.json")
        data = read_json(path)
        mesh_ids = [step["objects"][0]["mesh"] for step in data["steps"]]
        self.assertEqual(mesh_ids[0], mesh_ids[1])
        self.assertNotEqual(mesh_ids[0], mesh_ids[2])
        self.assertEqual(data["meshes"][mesh_ids[0]]["positions"][-1], 1)
        self.assertEqual(data["meshes"][mesh_ids[2]]["positions"][-1], 8)
        self.assertEqual(len(data["meshes"]), 2)
        self.assertTrue(all(step["objects"][0]["id"] == "holder" for step in data["steps"]))

    def test_failed_checkpoint_is_not_partially_published(self):
        recorder = Recorder("Failure")
        recorder.save_step("Good", objects={"holder": MutableShape()}, step_id="good")
        with self.assertRaises(ValueError):
            recorder.save_step("Bad", objects={"other": MutableShape()}, colors={"other": "invalid"})
        with self.assertRaises(ValueError):
            recorder.save_step("Duplicate", objects={"other": MutableShape()}, step_id="good")
        data = read_json(recorder.write(self.root / "replay.json"))
        self.assertEqual(len(data["steps"]), 1)
        self.assertEqual(len(data["meshes"]), 1)

    def test_atomic_replacement_and_repeatable_revision(self):
        recorder = Recorder("Stable")
        recorder.save_step("First", objects={"holder": MutableShape()})
        path = recorder.write(self.root / "replay.json")
        before = path.read_bytes()
        recorder.write(path)
        self.assertEqual(before, path.read_bytes())
        recorder.save_step("Second", objects={"holder": MutableShape()})
        recorder.write(path)
        self.assertNotEqual(json.loads(before)["revision"], read_json(path)["revision"])
        self.assertEqual(list(self.root.glob("*.tmp")), [])

    def test_concurrent_start_reuses_one_service(self):
        project = self.project()
        with ThreadPoolExecutor(2) as pool:
            states = list(pool.map(lambda _: start(project), range(2)))
        self.assertEqual(states[0]["instance"], states[1]["instance"])
        self.assertEqual(states[0]["port"], states[1]["port"])

    def test_isolation_restart_and_idempotent_stop(self):
        first, second = self.project("first"), self.project("second")
        with ThreadPoolExecutor(2) as pool:
            a, b = list(pool.map(start, [first, second]))
        self.assertNotEqual(a["port"], b["port"])
        self.assertTrue(stop(first))
        self.assertFalse(stop(first))
        self.assertIsNotNone(request_service(b))
        restarted = start(first)
        self.assertEqual(restarted["port"], a["port"])
        self.assertNotEqual(restarted["instance"], a["instance"])

    def test_occupied_previous_port_gets_a_new_port(self):
        project = self.project()
        old = start(project)
        stop(project)
        with socket.socket() as occupied:
            occupied.bind(("127.0.0.1", old["port"]))
            occupied.listen()
            new = start(project)
            self.assertNotEqual(new["port"], old["port"])
            self.assertIsNotNone(request_service(new))

    def test_updates_are_visible_and_private_files_are_not_served(self):
        project = self.project()
        state = start(project)
        old_revision = request_service(state)["revision"]
        recorder = Recorder("Updated")
        recorder.save_step("Replacement", objects={"holder": MutableShape()})
        recorder.write(project / ".cad-preview" / "replay.json")
        self.assertNotEqual(old_revision, request_service(state)["revision"])
        with urlopen(state["url"] + "api/project") as response:
            self.assertEqual(json.load(response)["title"], "Updated")
        for route in (".cad-preview/server.json", "../model.py"):
            with self.assertRaises(HTTPError) as caught:
                urlopen(state["url"] + route)
            self.assertEqual(caught.exception.code, 404)
        with self.assertRaises(HTTPError) as caught:
            urlopen(Request(state["url"] + "api/stop", data=b"{}"))
        self.assertEqual(caught.exception.code, 403)
        self.assertIsNotNone(request_service(state))

    def test_background_polling_does_not_prevent_idle_shutdown(self):
        state = start(self.project(), idle_seconds=0.6)
        saw_stopping = False
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline:
            status = request_service(state)
            if status is None:
                break
            saw_stopping |= status["state"] == "stopping"
            time.sleep(0.1)
        self.assertTrue(saw_stopping)
        self.assertIsNone(request_service(state))
        with socket.socket() as released:
            released.bind(("127.0.0.1", state["port"]))

    def test_localhost_alias_and_origin_validation(self):
        state = start(self.project())
        for host in (f"127.0.0.1:{state['port']}", f"localhost:{state['port']}"):
            with urlopen(Request(state["url"], headers={"Host": host})) as response:
                self.assertEqual(response.status, 200)
            with urlopen(Request(state["url"] + "api/activity", data=b"{}",
                                 headers={"Host": host, "Origin": f"http://{host}"})) as response:
                self.assertEqual(response.status, 200)
        with self.assertRaises(HTTPError) as caught:
            urlopen(Request(state["url"], headers={"Host": f"example.invalid:{state['port']}"}))
        self.assertEqual(caught.exception.code, 403)
        self.assertIn("url", json.loads(caught.exception.read()))
        with self.assertRaises(HTTPError) as caught:
            urlopen(Request(state["url"] + "api/activity", data=b"{}",
                            headers={"Host": f"localhost:{state['port']}",
                                     "Origin": "http://example.invalid"}))
        self.assertEqual(caught.exception.code, 403)


if __name__ == "__main__":
    unittest.main()
