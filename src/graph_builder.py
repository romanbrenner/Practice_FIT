from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def build_graph(relations_csv: str | Path, output_json: str | Path) -> dict[str, Any]:
    import csv

    nodes = {}
    edges = []

    with Path(relations_csv).open('r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            subj = row['subject']
            obj = row['object']
            pred = row['predicate']
            if subj not in nodes:
                nodes[subj] = {'id': subj, 'label': subj}
            if obj not in nodes:
                nodes[obj] = {'id': obj, 'label': obj}
            edges.append({'source': subj, 'target': obj, 'label': pred})

    graph = {'nodes': list(nodes.values()), 'edges': edges}
    Path(output_json).write_text(json.dumps(graph, ensure_ascii=False, indent=2), encoding='utf-8')
    return {'nodes': len(graph['nodes']), 'edges': len(graph['edges'])}


if __name__ == '__main__':
    base = Path(__file__).resolve().parents[1]
    info = build_graph(base / 'output' / 'relations.csv', base / 'output' / 'knowledge_graph.json')
    print(info)
