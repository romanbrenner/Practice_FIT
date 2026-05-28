from __future__ import annotations

import json
import re
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

DATE_RE = re.compile(r'\b\d{2}\.\d{2}\.\d{4}\b')
DOC_NUMBER_RE = re.compile(r'№\s*([A-ZА-Яa-zа-я0-9\-/]+)')
AMOUNT_RE = re.compile(r'(?:Сумма к оплате|Сумма к согласованию|Сумма)\s*:?\s*([\d\s]+,\d{2})\s*(RUB|USD|EUR)')
INN_RE = re.compile(r'ИНН\s*(\d{10,12})')
KPP_RE = re.compile(r'КПП\s*(\d{9})')
RS_RE = re.compile(r'Р/с\s*(\d{20})|Расчетный счет:\s*(\d{20})')
BIK_RE = re.compile(r'БИК\s*(\d{9})')
CONTRACT_RE = re.compile(r'договор[ау]?\s*№\s*([A-ZА-Яa-zа-я0-9\-/]+)\s*от\s*(\d{2}\.\d{2}\.\d{4})', re.IGNORECASE)
DEADLINE_RE = re.compile(r'(?:Срок оплаты|Срок платежа):\s*(?:до\s*)?(\d{2}\.\d{2}\.\d{4})')
STATUS_RE = re.compile(r'Статус:\s*([^\n]+)')
RESPONSIBLE_RE = re.compile(r'Ответственный:\s*([^\n]+)')
ROUTE_RE = re.compile(r'Маршрут согласования:\s*([^\n]+)')
PERIOD_RE = re.compile(r'Период:\s*с\s*(\d{2}\.\d{2}\.\d{4})\s*по\s*(\d{2}\.\d{2}\.\d{4})')


@dataclass
class ExtractionResult:
    source_file: str
    document_type: str
    entities: dict[str, Any]
    relations: list[dict[str, str]]
    process_steps: list[dict[str, Any]]


class FinancialDocumentExtractor:
    def classify_document(self, text: str) -> str:
        header = text[:300].lower()
        if 'счет на оплату' in header:
            return 'invoice'
        if 'платежное поручение' in header:
            return 'payment_order'
        if 'банковская выписка' in header:
            return 'bank_statement'
        if 'заявка на оплату' in header:
            return 'payment_request'
        if 'финансовый регламент' in header:
            return 'financial_regulation'
        if 'служебная записка по финансовому вопросу' in header:
            return 'free_form_financial_note'
        return 'unknown'

    def extract(self, text: str, source_file: str = '') -> ExtractionResult:
        doc_type = self.classify_document(text)
        entities = {'document_number': self._extract_doc_number(text)}
        relations: list[dict[str, str]] = []
        process_steps: list[dict[str, Any]] = []

        if doc_type == 'invoice':
            entities.update(self._extract_invoice(text))
            relations.extend(self._relations_for_common_doc(doc_type, entities))
        elif doc_type == 'payment_order':
            entities.update(self._extract_payment_order(text))
            relations.extend(self._relations_for_common_doc(doc_type, entities))
        elif doc_type == 'bank_statement':
            entities.update(self._extract_bank_statement(text))
            relations.extend(self._relations_for_statement(entities))
        elif doc_type == 'payment_request':
            entities.update(self._extract_payment_request(text))
            relations.extend(self._relations_for_common_doc(doc_type, entities))
        elif doc_type == 'financial_regulation':
            entities.update(self._extract_regulation(text))
            process_steps = self._extract_process_steps(text)
            relations.extend(self._relations_for_regulation(entities, process_steps))
        elif doc_type == 'free_form_financial_note':
            entities.update(self._extract_free_form_note_basic(text))
            relations.extend(self._relations_for_common_doc(doc_type, entities))

        return ExtractionResult(
            source_file=source_file,
            document_type=doc_type,
            entities=entities,
            relations=relations,
            process_steps=process_steps,
        )

    def _extract_doc_number(self, text: str) -> str | None:
        m = DOC_NUMBER_RE.search(text)
        return m.group(1) if m else None

    def _extract_invoice(self, text: str) -> dict[str, Any]:
        deadline_match = re.search(r'Желательный срок исполнения платежа\s*[—-]\s*(\d{2}\.\d{2}\.\d{4})', text)
        return {
            'document_date': self._first_date(text),
            'supplier': self._extract_by_label(text, 'Поставщик'),
            'buyer': self._extract_by_label(text, 'Покупатель'),
            'amount': self._extract_amount(text),
            'currency': self._extract_currency(text),
            'supplier_inn': self._extract_nth(INN_RE, text, 1),
            'buyer_inn': self._extract_nth(INN_RE, text, 2),
            'supplier_kpp': self._extract_nth(KPP_RE, text, 1),
            'buyer_kpp': self._extract_nth(KPP_RE, text, 2),
            'bank_account': self._extract_rs(text),
            'bik': self._extract_first(BIK_RE, text),
            'contract_number': self._extract_contract(text)[0],
            'contract_date': self._extract_contract(text)[1],
            'payment_purpose': self._extract_by_label(text, 'Предмет оплаты'),
            'payment_deadline': self._extract_deadline(text),
        }

    def _extract_payment_order(self, text: str) -> dict[str, Any]:
        return {
            'document_date': self._extract_by_label(text, 'Дата'),
            'payer': self._extract_by_label(text, 'Плательщик'),
            'receiver': self._extract_by_label(text, 'Получатель'),
            'amount': self._extract_amount(text),
            'currency': self._extract_currency(text),
            'purpose': self._extract_by_label(text, 'Назначение платежа'),
            'status': self._extract_first(STATUS_RE, text),
            'responsible': self._extract_first(RESPONSIBLE_RE, text),
            'contract_number': self._extract_contract(text)[0],
            'contract_date': self._extract_contract(text)[1],
        }

    def _extract_bank_statement(self, text: str) -> dict[str, Any]:
        period = PERIOD_RE.search(text)
        ops = []
        for line in text.splitlines():
            if '|' in line and 'Контрагент:' in line:
                parts = [p.strip() for p in line.split('|')]
                if len(parts) >= 5:
                    ops.append({
                        'date': parts[0],
                        'operation_type': parts[1],
                        'counterparty': parts[2].replace('Контрагент:', '').strip(),
                        'amount': parts[3].replace('Сумма:', '').strip(),
                        'purpose': parts[4].replace('Назначение:', '').strip(),
                    })
        return {
            'organization': self._extract_by_label(text, 'Организация'),
            'bank_account': self._extract_rs(text),
            'period_start': period.group(1) if period else None,
            'period_end': period.group(2) if period else None,
            'operations_count': len(ops),
            'operations': ops,
        }

    def _extract_payment_request(self, text: str) -> dict[str, Any]:
        return {
            'document_date': self._extract_by_label(text, 'Дата создания'),
            'department': self._extract_by_label(text, 'Подразделение'),
            'initiator': self._extract_by_label(text, 'Инициатор'),
            'counterparty': self._extract_by_label(text, 'Контрагент'),
            'payment_basis': self._extract_by_label(text, 'Основание оплаты'),
            'amount': self._extract_amount(text),
            'currency': self._extract_currency(text),
            'payment_deadline': self._extract_deadline(text),
            'approval_route': self._extract_first(ROUTE_RE, text),
            'status': self._extract_first(STATUS_RE, text),
        }


    def _extract_free_form_note_basic(self, text: str) -> dict[str, Any]:
        """Минимальное rule-based извлечение из свободной служебной записки.

        Этот метод намеренно ограничен: такие документы добавлены в корпус,
        чтобы показать пользу нейросетевого модуля на более свободных формулировках.
        """
        contract = re.search(r'договор\s*№\s*([A-ZА-Яa-zа-я0-9\-/]+)', text, flags=re.IGNORECASE)
        amount = re.search(r'Сумма платежа составляет\s*([\d\s]+,\d{2})\s*(RUB|USD|EUR)', text)
        counterparty = re.search(r'в пользу\s+([^\.]+)', text, flags=re.IGNORECASE)
        initiator = re.search(r'сотрудник\s+([А-ЯЁA-Z][^\s]+\s+[А-ЯЁA-Z]\.[А-ЯЁA-Z]\.)', text)
        department = re.search(r'из подразделения\s+([^\s]+(?:\s+[^\s]+)?)\s+сообщил', text, flags=re.IGNORECASE)
        deadline_match = re.search(r'Желательный срок исполнения платежа\s*[—-]\s*(\d{2}\.\d{2}\.\d{4})', text)
        return {
            'document_date': self._first_date(text),
            'initiator': initiator.group(1).strip() if initiator else None,
            'department': department.group(1).strip() if department else None,
            'counterparty': counterparty.group(1).strip() if counterparty else None,
            'amount': amount.group(1).replace(' ', '') if amount else None,
            'currency': amount.group(2) if amount else None,
            'contract_number': contract.group(1) if contract else None,
            'payment_deadline': deadline_match.group(1) if deadline_match else self._extract_deadline(text),
        }

    def _extract_regulation(self, text: str) -> dict[str, Any]:
        title = self._extract_by_label(text, 'Название')
        roles = sorted(set(re.findall(
            r'Инициатор платежа|Руководитель подразделения|Финансовый менеджер|Главный бухгалтер|Казначей|Финансовый директор',
            text,
            flags=re.IGNORECASE
        )))
        return {
            'title': title,
            'roles': roles,
            'steps_count': len(re.findall(r'^\d+\.', text, flags=re.MULTILINE)),
        }

    def _extract_process_steps(self, text: str) -> list[dict[str, Any]]:
        steps = []
        lines = re.findall(r'^(\d+)\.\s*(.+)$', text, flags=re.MULTILINE)
        role_patterns = [
            'Инициатор платежа', 'Руководитель подразделения', 'Финансовый менеджер',
            'Главный бухгалтер', 'Казначей', 'Финансовый директор'
        ]
        for num, content in lines:
            actor = None
            for role in role_patterns:
                if role.lower() in content.lower():
                    actor = role
                    break
            condition = None
            if 'Если ' in content or 'если ' in content:
                condition = content[content.lower().find('если'):].strip()
            steps.append({
                'step_number': int(num),
                'actor': actor,
                'action_text': content,
                'condition': condition,
            })
        return steps

    def _relations_for_common_doc(self, doc_type: str, entities: dict[str, Any]) -> list[dict[str, str]]:
        doc_id = f"{doc_type}:{entities.get('document_number') or 'unknown'}"
        mapping = []
        key_roles = ['supplier', 'buyer', 'payer', 'receiver', 'counterparty', 'initiator', 'department']
        for key in key_roles:
            if entities.get(key):
                mapping.append({'subject': doc_id, 'predicate': f'has_{key}', 'object': str(entities[key])})
        if entities.get('amount') and entities.get('currency'):
            mapping.append({'subject': doc_id, 'predicate': 'has_amount', 'object': f"{entities['amount']} {entities['currency']}"})
        if entities.get('document_date'):
            mapping.append({'subject': doc_id, 'predicate': 'has_date', 'object': str(entities['document_date'])})
        if entities.get('contract_number'):
            mapping.append({'subject': doc_id, 'predicate': 'based_on_contract', 'object': str(entities['contract_number'])})
        if entities.get('status'):
            mapping.append({'subject': doc_id, 'predicate': 'has_status', 'object': str(entities['status'])})
        return mapping

    def _relations_for_statement(self, entities: dict[str, Any]) -> list[dict[str, str]]:
        doc_id = f"bank_statement:{entities.get('bank_account') or 'unknown'}"
        rels = []
        if entities.get('organization'):
            rels.append({'subject': doc_id, 'predicate': 'belongs_to', 'object': entities['organization']})

        for index, op in enumerate(entities.get('operations', []), start=1):
            op_id = f"operation:{index}"
            rels.append({'subject': doc_id, 'predicate': 'contains_operation', 'object': op_id})
            if op.get('date'):
                rels.append({'subject': op_id, 'predicate': 'has_operation_date', 'object': op['date']})
            if op.get('operation_type'):
                rels.append({'subject': op_id, 'predicate': 'has_operation_type', 'object': op['operation_type']})
            if op.get('counterparty'):
                rels.append({'subject': op_id, 'predicate': 'has_operation_counterparty', 'object': op['counterparty']})
            if op.get('amount'):
                rels.append({'subject': op_id, 'predicate': 'has_operation_amount', 'object': op['amount']})
            if op.get('purpose'):
                rels.append({'subject': op_id, 'predicate': 'has_operation_purpose', 'object': op['purpose']})
        return rels

    def _relations_for_regulation(self, entities: dict[str, Any], steps: list[dict[str, Any]]) -> list[dict[str, str]]:
        doc_id = f"financial_regulation:{entities.get('title') or 'unknown'}"
        rels = []
        for role in entities.get('roles', []):
            rels.append({'subject': doc_id, 'predicate': 'defines_role', 'object': role})
        previous_step = None
        for step in steps:
            step_id = f"step_{step['step_number']}"
            rels.append({'subject': doc_id, 'predicate': 'contains_step', 'object': step_id})
            if step.get('actor'):
                rels.append({'subject': step_id, 'predicate': 'performed_by', 'object': step['actor']})
            if previous_step is not None:
                rels.append({'subject': previous_step, 'predicate': 'followed_by', 'object': step_id})
            previous_step = step_id
        return rels

    def _extract_by_label(self, text: str, label: str) -> str | None:
        m = re.search(rf'{re.escape(label)}:\s*([^\n]+)', text)
        return m.group(1).strip() if m else None

    def _extract_amount(self, text: str) -> str | None:
        m = AMOUNT_RE.search(text)
        return m.group(1).replace(' ', '') if m else None

    def _extract_currency(self, text: str) -> str | None:
        m = AMOUNT_RE.search(text)
        return m.group(2) if m else None

    def _extract_first(self, pattern: re.Pattern, text: str) -> str | None:
        m = pattern.search(text)
        return m.group(1).strip() if m else None

    def _extract_nth(self, pattern: re.Pattern, text: str, n: int) -> str | None:
        matches = list(pattern.finditer(text))
        if len(matches) >= n:
            return matches[n - 1].group(1)
        return None

    def _extract_rs(self, text: str) -> str | None:
        m = RS_RE.search(text)
        if not m:
            return None
        return m.group(1) or m.group(2)

    def _extract_contract(self, text: str) -> tuple[str | None, str | None]:
        m = CONTRACT_RE.search(text)
        if not m:
            return None, None
        return m.group(1), m.group(2)

    def _extract_deadline(self, text: str) -> str | None:
        m = DEADLINE_RE.search(text)
        return m.group(1) if m else None

    def _first_date(self, text: str) -> str | None:
        m = DATE_RE.search(text)
        return m.group(0) if m else None


def result_to_dict(result: ExtractionResult) -> dict[str, Any]:
    return asdict(result)



def process_file(input_file: str | Path, output_dir: str | Path, method: str = 'rule') -> dict[str, Any]:
    """Обрабатывает один конкретный .txt документ.

    Результат сохраняется отдельно, чтобы не смешивать одиночный запуск
    с обработкой всего корпуса:
    - output/single/<имя_файла>_result.json
    - output/single/<имя_файла>_relations.csv
    - output/single/<имя_файла>_process_steps.csv
    """
    file_path = Path(input_file)
    if not file_path.exists():
        raise FileNotFoundError(f'Файл не найден: {file_path}')
    if file_path.suffix.lower() != '.txt':
        raise ValueError('Сейчас поддерживаются только текстовые файлы .txt')

    output_path = Path(output_dir) / 'single'
    output_path.mkdir(parents=True, exist_ok=True)

    from src.neural_extractor import get_extractor

    extractor = get_extractor(method)
    text = file_path.read_text(encoding='utf-8')
    result = extractor.extract(text, source_file=file_path.name)
    payload = result_to_dict(result)

    result_path = output_path / f'{file_path.stem}_result.json'
    relations_path = output_path / f'{file_path.stem}_relations.csv'
    process_steps_path = output_path / f'{file_path.stem}_process_steps.csv'

    result_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    _write_csv(relations_path, [{'source_file': result.source_file, **rel} for rel in result.relations])
    _write_csv(process_steps_path, [{'source_file': result.source_file, **step} for step in result.process_steps])

    summary = {
        'mode': 'single_file',
        'extraction_method': method,
        'source_file': file_path.name,
        'document_type': result.document_type,
        'entities_extracted': len([v for v in result.entities.values() if v not in (None, '', [], {})]),
        'relations_extracted': len(result.relations),
        'process_steps_extracted': len(result.process_steps),
        'result_file': str(result_path),
        'relations_file': str(relations_path),
        'process_steps_file': str(process_steps_path),
    }
    return summary

def process_directory(input_dir: str | Path, output_dir: str | Path, method: str = 'rule') -> dict[str, Any]:
    input_path = Path(input_dir)
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    from src.neural_extractor import get_extractor

    extractor = get_extractor(method)

    results = []
    flat_rows = []
    relation_rows = []
    process_rows = []

    for file_path in sorted(input_path.glob('*.txt')):
        text = file_path.read_text(encoding='utf-8')
        result = extractor.extract(text, source_file=file_path.name)
        payload = result_to_dict(result)
        results.append(payload)

        flat_rows.append({
            'source_file': result.source_file,
            'document_type': result.document_type,
            **{k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v for k, v in result.entities.items()}
        })
        for rel in result.relations:
            relation_rows.append({'source_file': result.source_file, **rel})
        for step in result.process_steps:
            process_rows.append({'source_file': result.source_file, **step})

    (output_path / 'extraction_results.json').write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8'
    )

    _write_csv(output_path / 'entities.csv', flat_rows)
    _write_csv(output_path / 'relations.csv', relation_rows)
    _write_csv(output_path / 'process_steps.csv', process_rows)

    summary = {
        'documents_processed': len(results),
        'extraction_method': method,
        'document_type_counts': _count_by_key(results, 'document_type'),
        'relations_extracted': len(relation_rows),
        'process_steps_extracted': len(process_rows),
    }
    (output_path / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    return summary


def _count_by_key(items: list[dict[str, Any]], key: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in items:
        val = item.get(key, 'unknown')
        counts[val] = counts.get(val, 0) + 1
    return counts


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    import csv
    if not rows:
        path.write_text('', encoding='utf-8')
        return
    fieldnames = []
    seen = set()
    for row in rows:
        for key in row.keys():
            if key not in seen:
                fieldnames.append(key)
                seen.add(key)
    with path.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    base = Path(__file__).resolve().parents[1]
    summary = process_directory(base / 'data' / 'raw', base / 'output', method='rule')
    print(json.dumps(summary, ensure_ascii=False, indent=2))
