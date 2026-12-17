import csv
import os
import sqlite3
import tkinter as tk
from datetime import date
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from model import CRITERIA, add_curator, add_score, connect, delete_curator, demo, ranking


def field(parent, label, initial="", options=None, width=20):
    frame = ttk.Frame(parent)
    frame.pack(side="left", padx=(0, 10), anchor="s")
    ttk.Label(frame, text=label).pack(anchor="w")
    value = tk.StringVar(value=initial)
    if options is None:
        control = ttk.Entry(frame, textvariable=value, width=width)
    else:
        control = ttk.Combobox(frame, textvariable=value, values=options, state="readonly", width=width)
    control.pack(pady=(4, 0))
    return value, control


def table(parent, columns):
    frame = ttk.Frame(parent)
    frame.pack(fill="both", expand=True, pady=12)
    tree = ttk.Treeview(frame, columns=list(range(len(columns))), show="headings", selectmode="browse")
    for i, (name, width) in enumerate(columns):
        tree.heading(i, text=name)
        tree.column(i, width=width, minwidth=40)
    scroll = ttk.Scrollbar(frame, command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    tree.pack(fill="both", expand=True)
    return tree


class App:
    headers = ("Место", "Куратор", "Группа", "Оценок", "Средний балл")

    def __init__(self, root, db):
        self.root, self.db = root, db
        root.title("Рейтинг кураторов • МДК.05.02")
        root.geometry("1000x600")
        root.minsize(890, 500)
        top = tk.Frame(root, bg="#163c48", padx=22, pady=14)
        top.pack(fill="x")
        tk.Label(top, text="Рейтинг кураторов", font=("Segoe UI", 20, "bold"),
                 fg="white", bg="#163c48").pack(side="left")
        ttk.Button(top, text="Загрузить демопример", command=lambda: self.run(self.load_demo)).pack(side="right")
        tabs = ttk.Notebook(root)
        tabs.pack(fill="both", expand=True, padx=16, pady=12)
        rank, journal, directory = [ttk.Frame(tabs, padding=14) for _ in range(3)]
        for frame, title in zip((rank, journal, directory), ("Рейтинг", "Журнал оценок", "Кураторы и группы")):
            tabs.add(frame, text=title)
        filt = self.bar(rank)
        self.start, _ = field(filt, "С даты (ГГГГ-ММ-ДД)", width=17)
        self.end, _ = field(filt, "По дату включительно", width=17)
        self.period = ("", "")
        self.button(filt, "Применить", self.filter)
        self.button(filt, "Сбросить", self.reset)
        self.button(filt, "Сохранить CSV", self.export)
        self.rank_table = table(rank, list(zip(self.headers, (70, 260, 100, 100, 120))))
        self.caption = ttk.Label(rank)
        self.caption.pack(anchor="w")
        line = self.bar(directory)
        self.name, _ = field(line, "ФИО куратора", width=35)
        self.group, _ = field(line, "Учебная группа", width=18)
        self.button(line, "Добавить", self.create_curator)
        self.people = table(directory, [("Куратор", 300), ("Группа", 150)])
        self.button(self.bar(directory), "Удалить выбранного куратора", self.remove_curator)
        line = self.bar(journal)
        self.person, self.selector = field(line, "Куратор и группа", options=(), width=29)
        self.day, _ = field(line, "Дата", date.today().isoformat(), width=13)
        self.criterion, _ = field(line, "Критерий", CRITERIA[0], CRITERIA, 27)
        self.score, _ = field(line, "Балл", "5", tuple("12345"), 4)
        line = self.bar(journal)
        self.note, _ = field(line, "Комментарий", width=48)
        self.button(line, "Записать оценку", self.record)
        self.button(line, "Удалить выбранную", self.remove)
        self.log = table(journal, [("Дата", 90), ("Куратор", 145), ("Группа", 65),
                                   ("Критерий", 165), ("Балл", 50), ("Комментарий", 200)])
        self.refresh()

    def run(self, action):
        try:
            action()
        except (ValueError, sqlite3.Error, OSError) as exc:
            messagebox.showerror("Не удалось выполнить действие", str(exc), parent=self.root)

    def bar(self, parent):
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=(0, 7))
        return row

    def button(self, row, label, action):
        ttk.Button(row, text=label, command=lambda: self.run(action)).pack(side="left", anchor="s", padx=3)

    def filter(self):
        candidate = self.start.get().strip(), self.end.get().strip()
        rows = ranking(self.db, *candidate)
        self.period = candidate
        self.show_rank(rows)

    def reset(self):
        self.start.set("")
        self.end.set("")
        self.filter()

    def show_rank(self, rows):
        self.rank_table.delete(*self.rank_table.get_children())
        for place, name, cohort, count, mean in rows:
            self.rank_table.insert("", "end", values=(place or "—", name, cohort, count,
                                                       f"{mean:.2f}" if count else "—"))
        start, end = self.period
        period = f"{start or 'начало учёта'} — {end or 'последняя запись'}" if start or end else "всё время"
        self.caption.config(text=f"Период: {period}    •    Групп: {len(rows)}    •    Оценок: {sum(r[3] for r in rows)}")

    def refresh(self):
        self.show_rank(ranking(self.db, *self.period))
        self.people.delete(*self.people.get_children())
        self.ids = {}
        for key, name, cohort in self.db.execute("SELECT id, name, cohort FROM curator ORDER BY name, cohort"):
            self.people.insert("", "end", iid=str(key), values=(name, cohort))
            self.ids[f"{cohort} · {name} (№{key})"] = key
        self.selector.configure(values=list(self.ids))
        if self.person.get() not in self.ids:
            self.person.set(next(iter(self.ids), ""))
        self.log.delete(*self.log.get_children())
        for key, *values in self.db.execute("""
            SELECT e.id, e.day, c.name, c.cohort, e.criterion, e.score, e.note
            FROM evaluation e JOIN curator c ON c.id=e.curator_id ORDER BY e.day DESC, e.id DESC
        """):
            self.log.insert("", "end", iid=str(key), values=values)

    def create_curator(self):
        add_curator(self.db, self.name.get(), self.group.get())
        self.name.set("")
        self.group.set("")
        self.refresh()

    def remove_curator(self):
        selected = self.people.selection()
        if not selected:
            raise ValueError("Выберите куратора в списке.")
        key = int(selected[0])
        name, cohort = self.people.item(selected[0], "values")
        count = self.db.execute("SELECT COUNT(*) FROM evaluation WHERE curator_id = ?", (key,)).fetchone()[0]
        if messagebox.askyesno(
            "Удалить куратора?",
            f"Удалить куратора {name} из группы {cohort}?\n"
            f"Также будут удалены записи в журнале оценок: {count}.",
            parent=self.root,
        ):
            delete_curator(self.db, key)
            self.refresh()

    def record(self):
        if self.person.get() not in self.ids:
            raise ValueError("Сначала добавьте куратора на вкладке «Кураторы и группы».")
        add_score(self.db, self.ids[self.person.get()], self.day.get(), self.criterion.get(),
                  self.score.get(), self.note.get())
        self.note.set("")
        self.refresh()

    def remove(self):
        selected = self.log.selection()
        if not selected:
            raise ValueError("Выберите оценку в журнале.")
        if messagebox.askyesno("Удалить оценку?", "Эта запись будет удалена из журнала.", parent=self.root):
            with self.db:
                self.db.execute("DELETE FROM evaluation WHERE id=?", (selected[0],))
            self.refresh()

    def load_demo(self):
        demo(self.db)
        self.refresh()

    def export(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="rating.csv",
                                            filetypes=[("Таблица CSV", "*.csv")])
        if path:
            with open(path, "w", encoding="utf-8-sig", newline="") as out:
                writer = csv.writer(out, delimiter=";")
                writer.writerow(self.headers)
                for item in self.rank_table.get_children():
                    writer.writerow(self.rank_table.item(item, "values"))


if __name__ == "__main__":
    folder = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "CuratorRating"
    folder.mkdir(parents=True, exist_ok=True)
    db = connect(folder / "rating.sqlite3")
    try:
        window = tk.Tk()
        App(window, db)
        window.mainloop()
    finally:
        db.close()
