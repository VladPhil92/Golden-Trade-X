"""Tkinter baseline; no broker, journal, network or trading imports."""
import argparse
import json
import tkinter as tk
from tkinter import ttk

from dashboard.benchmark.fixture import payload, digest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--smoke', action='store_true', help='Run explicit GUI functional diagnostic and exit')
    args = parser.parse_args(argv)
    data = payload()
    root = tk.Tk()
    root.title("GTX | Benchmark Tkinter | SYNTHETIC")
    root.geometry("1050x720")
    root.minsize(720, 480)
    body = ttk.Frame(root, padding=12)
    body.pack(fill="both", expand=True)
    nav = ttk.Frame(body)
    nav.pack(side="left", fill="y")
    content = ttk.Frame(body, padding=12)
    content.pack(side="left", fill="both", expand=True)
    title = tk.StringVar(value=data["views"][0])
    buttons = []
    for view in data["views"]:
        button = ttk.Button(nav, text=view, command=lambda name=view: title.set(name))
        button.pack(fill="x", pady=2)
        buttons.append(button)
    ttk.Label(content, text="SINTÉTICO · N/D cuenta · SIN ÓRDENES").pack(anchor="w")
    ttk.Label(content, textvariable=title, font=("TkDefaultFont", 18)).pack(anchor="w")
    chart = tk.Canvas(content, height=200, background="#1A1D27", highlightthickness=0)
    chart.pack(fill="x", pady=8)
    table = ttk.Treeview(content, columns=("id", "value"), show="headings", height=10)
    table.heading("id", text="ID sintético")
    table.heading("value", text="Valor arbitrario")
    scroll = ttk.Scrollbar(content, orient="vertical", command=table.yview)
    table.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    table.pack(fill="both", expand=True)
    state = {"index": 0, "timer": None}
    active = tk.BooleanVar(value=False)

    def draw(_event=None):
        points = data["frames"][state["index"]]["points"]
        w, h = max(chart.winfo_width(), 2), max(chart.winfo_height(), 2)
        coords = [v for i, point in enumerate(points)
                  for v in (i * (w - 1) / (len(points) - 1), (100 - point) * (h - 1) / 100)]
        chart.delete("all")
        chart.create_line(*coords, fill="#C6A36D", width=2)

    def refresh():
        rows = data["frames"][state["index"]]["rows"]
        for row in rows:
            key = row["id"]
            if table.exists(key):
                table.item(key, values=(key, row["value"]))
            else:
                table.insert("", "end", iid=key, values=(key, row["value"]))
        draw()

    def tick():
        state["timer"] = None
        if active.get():
            state["index"] ^= 1
            refresh()
            state["timer"] = root.after(1000, tick)

    def toggle():
        if state["timer"] is not None:
            root.after_cancel(state["timer"])
            state["timer"] = None
        if active.get():
            state["timer"] = root.after(1000, tick)

    ttk.Checkbutton(nav, text="Refresh 1 Hz", variable=active, command=toggle).pack(pady=8)
    ttk.Label(nav, text="Fixture: " + digest()[:12]).pack()
    chart.bind("<Configure>", draw)
    refresh()
    if args.smoke:
        try:
            root.update()
            for view, button in zip(data["views"], buttons):
                button.invoke()
                root.update()
                if title.get() != view:
                    raise RuntimeError("Navigation failed")
            if len(table.get_children()) != 100:
                raise RuntimeError("Table count mismatch")
            for index in (1, 0):
                state["index"] = index
                refresh()
                root.update()
                if int(table.item("F-000", "values")[1]) != data["frames"][index]["rows"][0]["value"]:
                    raise RuntimeError("Table refresh failed")
                items = chart.find_all()
                if len(items) != 1 or len(chart.coords(items[0])) != 2000:
                    raise RuntimeError("Chart workload mismatch")
            print(json.dumps({"candidate": "tkinter", "status": "GUI_FUNCTIONAL_SMOKE",
                              "fixture_sha256": digest(), "views_checked": 12, "rows": 100,
                              "points": 1000, "frames_checked": 2,
                              "rendered_frame_timing_measured": False,
                              "framework_selected": None, "operational_authority": False}))
        finally:
            root.destroy()
        return 0
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
