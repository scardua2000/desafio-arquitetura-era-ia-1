#!/usr/bin/env python3
"""Measure direct module coupling and abstractness without importing the application."""

import argparse
import ast
import csv
import html
from collections import defaultdict
from pathlib import Path


RESULTS = Path(__file__).resolve().parent / "results"


def module_names(source):
    return {
        ".".join((source.name, *path.relative_to(source).with_suffix("").parts)): path
        for path in sorted(source.rglob("*.py"))
        if path.name != "__init__.py"
    }


def dependencies(tree, current, modules):
    result = set()
    package = current.split(".")[:-1]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                parts = alias.name.split(".")
                result.update(".".join(parts[:index]) for index in range(1, len(parts) + 1)
                              if ".".join(parts[:index]) in modules)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                if node.level > len(package):
                    continue
                prefix = package[:len(package) - node.level + 1]
                base = ".".join(prefix + (node.module.split(".") if node.module else []))
            else:
                base = node.module or ""
            if base in modules:
                result.add(base)
            for alias in node.names:
                candidate = f"{base}.{alias.name}" if base else alias.name
                if candidate in modules:
                    result.add(candidate)
    result.discard(current)
    return result


def abstractness(tree):
    aliases = {"typing.Protocol", "abc.ABC"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in ("typing", "abc"):
                    aliases.add(f"{alias.asname or alias.name}.{'Protocol' if alias.name == 'typing' else 'ABC'}")
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            for alias in node.names:
                if (node.module, alias.name) in (("typing", "Protocol"), ("abc", "ABC")):
                    aliases.add(alias.asname or alias.name)
    classes = [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]
    abstract = sum(any(ast.unparse(base.value if isinstance(base, ast.Subscript) else base) in aliases
                       for base in node.bases) for node in classes)
    return abstract / len(classes) if classes else 0.0


def measure(source):
    modules = module_names(source)
    if not modules:
        raise ValueError(f"Nenhum módulo .py encontrado em {source}")
    imports = {}
    abstracts = {}
    for name, path in modules.items():
        tree = ast.parse(path.read_bytes(), filename=str(path))
        imports[name] = dependencies(tree, name, modules)
        abstracts[name] = abstractness(tree)
    incoming = {name: 0 for name in modules}
    for targets in imports.values():
        for target in targets:
            incoming[target] += 1
    rows = []
    for name in modules:
        ca, ce = incoming[name], len(imports[name])
        instability = ce / (ca + ce) if ca + ce else 0.0
        abstraction = abstracts[name]
        rows.append((name, ca, ce, instability, abstraction, abs(abstraction + instability - 1)))
    return rows


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(("component", "ca", "ce", "i", "a", "d"))
        for name, ca, ce, instability, abstraction, distance in rows:
            writer.writerow((name, ca, ce, f"{instability:.2f}", f"{abstraction:.2f}", f"{distance:.2f}"))


def write_svg(path, rows, title):
    width, plot, left, top = 1040, 500, 80, 80
    height = max(680, 150 + len(rows) * 26)
    def x(value):
        return left + value * plot
    def y(value):
        return top + (1 - value) * plot
    elements = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<g font-family="Arial, sans-serif" fill="#172033">',
        f'<text x="80" y="32" font-size="22" font-weight="bold">Abstratividade × Instabilidade — {html.escape(title)}</text>',
        f'<rect x="{x(0)}" y="{y(.5)}" width="250" height="250" fill="#fee2e2"/>',
        f'<rect x="{x(.5)}" y="{y(1)}" width="250" height="250" fill="#fef3c7"/>',
        f'<text x="{x(.03)}" y="{y(.46)}" font-size="14" fill="#991b1b">Zona de dor</text>',
        f'<text x="{x(.57)}" y="{y(.96)}" font-size="14" fill="#92400e">Zona de inutilidade</text>',
    ]
    for index in range(6):
        value = index / 5
        elements.extend([
            f'<line x1="{x(value)}" y1="{y(0)}" x2="{x(value)}" y2="{y(1)}" stroke="#d1d5db"/>',
            f'<line x1="{x(0)}" y1="{y(value)}" x2="{x(1)}" y2="{y(value)}" stroke="#d1d5db"/>',
            f'<text x="{x(value)}" y="{y(0) + 22}" text-anchor="middle" font-size="13">{value:.1f}</text>',
            f'<text x="{x(0) - 12}" y="{y(value) + 4}" text-anchor="end" font-size="13">{value:.1f}</text>',
        ])
    elements.extend([
        f'<line x1="{x(0)}" y1="{y(1)}" x2="{x(1)}" y2="{y(0)}" stroke="#1d4ed8" stroke-width="2" stroke-dasharray="7 5"/>',
        f'<text x="{x(.23)}" y="{y(.77) - 10}" font-size="13" fill="#1d4ed8">Main Sequence: A + I = 1</text>',
        f'<rect x="{left}" y="{top}" width="{plot}" height="{plot}" fill="none" stroke="#172033"/>',
        f'<text x="{x(.5)}" y="{y(0) + 50}" text-anchor="middle" font-size="16">Instabilidade (I)</text>',
        f'<text transform="translate(20 {y(.5)}) rotate(-90)" text-anchor="middle" font-size="16">Abstratividade (A)</text>',
        '<text x="620" y="78" font-size="16" font-weight="bold">Componentes (I, A)</text>',
    ])
    groups = defaultdict(list)
    for index, (name, _, _, instability, abstraction, _) in enumerate(rows, 1):
        groups[(instability, abstraction)].append(index)
        label = html.escape(name)
        elements.append(f'<text x="620" y="{100 + (index - 1) * 26}" font-size="14">{index}. {label} ({instability:.2f}, {abstraction:.2f})</text>')
    for (instability, abstraction), indices in groups.items():
        px, py = x(instability), y(abstraction)
        numbers = ",".join(map(str, indices))
        elements.append(f'<circle cx="{px}" cy="{py}" r="6" fill="#1d4ed8" stroke="white" stroke-width="2"/>')
        label_x = px - 10 if instability > .8 else px + 10
        anchor = "end" if instability > .8 else "start"
        label_y = py - (26 if .78 <= instability <= .82 else 10) if abstraction < .08 else py + 17
        elements.append(f'<text x="{label_x}" y="{label_y}" text-anchor="{anchor}" font-size="13" font-weight="bold" fill="#1e3a8a">{numbers}</text>')
    elements.append('</g></svg>\n')
    path.write_text("\n".join(elements), encoding="utf-8", newline="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="pasta app/helpdesk do checkout a medir")
    parser.add_argument("name", help="nome do resultado, sem extensão ou diretório")
    args = parser.parse_args()
    if not args.source.is_dir():
        parser.error("a pasta de código não existe")
    if args.name in ("", ".", "..") or not all(char.isalnum() or char in "-_" for char in args.name):
        parser.error("o nome deve conter apenas letras, números, hífen ou sublinhado")
    rows = measure(args.source.resolve())
    RESULTS.mkdir(parents=True, exist_ok=True)
    csv_path, svg_path = RESULTS / f"{args.name}.csv", RESULTS / f"{args.name}.svg"
    write_csv(csv_path, rows)
    write_svg(svg_path, rows, args.name)
    print(f"{csv_path}\n{svg_path}")


if __name__ == "__main__":
    main()
