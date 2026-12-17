import csv
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from app import App
from model import CRITERIA, add_curator, add_score, connect, demo, ranking


class ProjectTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.path = self.folder / "db.sqlite3"
        self.db = connect(self.path)
        self.addCleanup(self.db.close)

    def test_ties_boundaries_and_empty_groups(self):
        for i in range(4):
            key = add_curator(self.db, f"Куратор {i}", f"ИС-{i}")
            if i < 3:
                add_score(self.db, key, "2026-10-01", CRITERIA[0], [5, 5, 4][i])
        add_score(self.db, 1, "2026-09-30", CRITERIA[0], 1)
        rows = ranking(self.db, "2026-10-01", "2026-10-01")
        self.assertEqual([r[0] for r in rows], [1, 1, 3, None])
        self.assertEqual(rows[-1][3:], (0, None))
        self.assertEqual(ranking(self.db, end="2026-09-30")[0][-1], 1)

    def test_constraints(self):
        key = add_curator(self.db, "Иван", "ис-1")
        with self.assertRaises(ValueError):
            add_curator(self.db, "Другой", " ИС-1 ")
        for day, score in [("2026-02-31", 4), ("2026-12-01", 6)]:
            with self.assertRaises(ValueError):
                add_score(self.db, key, day, CRITERIA[0], score)
        add_score(self.db, key, "2026-12-01", CRITERIA[0], 4)
        with self.assertRaises(ValueError):
            add_score(self.db, key, "2026-12-01", CRITERIA[0], 2)
        with self.assertRaises(ValueError):
            ranking(self.db, "2026-12-02", "2026-12-01")

    def test_demo_persists(self):
        demo(self.db)
        with self.assertRaises(ValueError):
            demo(self.db)
        reopened = connect(self.path)
        self.addCleanup(reopened.close)
        self.assertEqual([r[-1] for r in ranking(reopened)], [4.5, 4, None])

    def test_window_workflow(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        ui = App(root, self.db)
        root.update_idletasks()
        ui.name.set("Демо")
        ui.group.set("ИС-1")
        ui.create_curator()
        ui.record()
        self.assertEqual(len(ui.log.get_children()), 1)
        ui.start.set(ui.day.get())
        ui.end.set(ui.day.get())
        ui.filter()
        out = self.folder / "report.csv"
        with patch("app.filedialog.asksaveasfilename", return_value=str(out)):
            ui.export()
        with out.open(encoding="utf-8-sig", newline="") as stream:
            self.assertEqual(list(csv.reader(stream, delimiter=";"))[1],
                             ["1", "Демо", "ИС-1", "1", "5.00"])
        ui.log.selection_set(ui.log.get_children()[0])
        with patch("app.messagebox.askyesno", return_value=True):
            ui.remove()
        self.assertFalse(ui.log.get_children())
        self.assertEqual(ranking(self.db)[0][-1], None)

    def test_delete_curator_from_directory(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        demo(self.db)
        ui = App(root, self.db)
        root.update_idletasks()
        ui.people.selection_set("1")
        with patch("app.messagebox.askyesno", return_value=False):
            ui.remove_curator()
        self.assertIn("1", ui.people.get_children())
        self.assertEqual(len(ui.log.get_children()), 3)

        with patch("app.messagebox.askyesno", return_value=True) as confirm:
            ui.remove_curator()
        self.assertIn("журнале оценок: 2", confirm.call_args.args[1])
        self.assertNotIn("1", ui.people.get_children())
        self.assertEqual(len(ui.log.get_children()), 1)
        self.assertEqual([row[2] for row in ranking(self.db)], ["ИС-22", "ИС-23"])
        self.assertNotIn("ИС-21", ui.person.get())
        add_curator(self.db, "Новый куратор", "ИС-21")
