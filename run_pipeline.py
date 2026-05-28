from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from src.generate_corpus import DEFAULT_COUNTS, corpus_exists, generate_corpus
from src.extractor import process_directory, process_file
from src.graph_builder import build_graph


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description='Пайплайн извлечения знаний из финансовых документов.'
    )
    parser.add_argument(
        '--input', '-i',
        type=str,
        default=None,
        help='Путь к конкретному .txt документу. Если указан, обрабатывается только этот файл.'
    )
    parser.add_argument(
        '--force-generate',
        action='store_true',
        help='Перегенерировать корпус документов, даже если он уже существует.'
    )
    parser.add_argument(
        '--skip-generate',
        action='store_true',
        help='Не генерировать корпус. Полезно, если нужно обработать уже существующие файлы из data/raw.'
    )
    parser.add_argument(
        '--raw-dir',
        type=str,
        default=None,
        help='Папка с корпусом документов. По умолчанию data/raw.'
    )
    parser.add_argument(
        '--output-dir',
        type=str,
        default=None,
        help='Папка для результатов. По умолчанию output.'
    )
    parser.add_argument(
        '--method', '-m',
        choices=['rule', 'neural', 'hybrid'],
        default='rule',
        help=(
            'Метод извлечения: rule — правила и регулярные выражения; '
            'neural — языковая модель; hybrid — правила + языковая модель. '
            'Для neural/hybrid нужен LLM_API_KEY или OPENAI_API_KEY. Для Groq задайте LLM_BASE_URL и LLM_MODEL.'
        )
    )
    return parser.parse_args()


def ensure_corpus(raw_dir: Path, force_generate: bool = False, skip_generate: bool = False) -> dict[str, Any]:
    """Создает корпус только тогда, когда его еще нет.

    Раньше корпус пересоздавался при каждом запуске. Теперь логика такая:
    - если документы уже лежат в data/raw и есть manifest, генерация пропускается;
    - если документов нет, корпус создается автоматически;
    - если нужен новый корпус, используется флаг --force-generate.
    """
    if skip_generate:
        return {
            'status': 'skipped_by_user',
            'message': 'Генерация корпуса отключена флагом --skip-generate.'
        }

    exists, details = corpus_exists(raw_dir, DEFAULT_COUNTS)
    if exists and not force_generate:
        return {
            'status': 'already_exists',
            'message': 'Корпус уже был сгенерирован, повторная генерация не выполнялась.',
            'details': details,
        }

    stats = generate_corpus(raw_dir, overwrite=True)
    return {
        'status': 'generated',
        'message': 'Корпус документов создан заново.' if force_generate else 'Корпус документов создан.',
        'details': stats,
    }


def main() -> None:
    args = parse_args()

    base = Path(__file__).resolve().parent
    raw_dir = Path(args.raw_dir).resolve() if args.raw_dir else base / 'data' / 'raw'
    output_dir = Path(args.output_dir).resolve() if args.output_dir else base / 'output'
    output_dir.mkdir(parents=True, exist_ok=True)

    if args.input:
        input_file = Path(args.input).resolve()
        summary = process_file(input_file, output_dir, method=args.method)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return

    corpus_info = ensure_corpus(
        raw_dir=raw_dir,
        force_generate=args.force_generate,
        skip_generate=args.skip_generate,
    )
    processing_summary = process_directory(raw_dir, output_dir, method=args.method)
    graph_info = build_graph(output_dir / 'relations.csv', output_dir / 'knowledge_graph.json')

    final = {
        'corpus': corpus_info,
        'processing_summary': processing_summary,
        'knowledge_graph': graph_info,
    }
    (output_dir / 'pipeline_report.json').write_text(
        json.dumps(final, ensure_ascii=False, indent=2), encoding='utf-8'
    )
    print(json.dumps(final, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
