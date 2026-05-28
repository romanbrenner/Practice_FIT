from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

DOCUMENT_TYPE_LABELS_RU = {
    "invoice": "Счет на оплату",
    "payment_order": "Платежное поручение",
    "bank_statement": "Банковская выписка",
    "payment_request": "Заявка на оплату",
    "financial_regulation": "Финансовый регламент",
    "free_form_financial_note": "Служебная записка по финансовому вопросу",
    "unknown": "Неизвестный тип документа",
}

FIELD_LABELS_RU = {
    "source_file": "Файл",
    "document_type": "Тип документа",
    "document_number": "Номер документа",
    "document_date": "Дата документа",
    "supplier": "Поставщик",
    "buyer": "Покупатель",
    "payer": "Плательщик",
    "receiver": "Получатель",
    "counterparty": "Контрагент",
    "organization": "Организация",
    "bank_account": "Расчетный счет",
    "account": "Расчетный счет",
    "inn": "ИНН",
    "kpp": "КПП",
    "bik": "БИК",
    "amount": "Сумма",
    "currency": "Валюта",
    "contract_number": "Номер договора",
    "contract_date": "Дата договора",
    "payment_purpose": "Назначение платежа",
    "purpose": "Назначение",
    "payment_deadline": "Срок платежа",
    "period_start": "Начало периода",
    "period_end": "Конец периода",
    "operations_count": "Количество операций",
    "operation_count": "Количество операций",
    "operations": "Операции",
    "operation_date": "Дата операции",
    "operation_type": "Тип операции",
    "operation_counterparty": "Контрагент операции",
    "operation_amount": "Сумма операции",
    "operation_purpose": "Назначение операции",
    "payment_basis": "Основание оплаты",
    "status": "Статус",
    "responsible": "Ответственный",
    "initiator": "Инициатор",
    "requester": "Заявитель",
    "department": "Подразделение",
    "approval_route": "Маршрут согласования",
    "title": "Название",
    "roles": "Роли",
    "steps_count": "Количество шагов",
    "_extraction_method": "Метод извлечения",
    "_llm_model": "Языковая модель",
    "_llm_base_url": "Адрес LLM API",
    "_neural_extraction_error": "Ошибка нейросетевого модуля",
}

RELATION_LABELS_RU = {
    "has_supplier": "поставщик",
    "has_buyer": "покупатель",
    "has_amount": "сумма",
    "has_date": "дата",
    "based_on_contract": "договор",
    "has_contract": "договор",
    "has_contract_number": "номер договора",
    "has_contract_date": "дата договора",
    "has_payer": "плательщик",
    "has_receiver": "получатель",
    "has_purpose": "назначение платежа",
    "has_payment_purpose": "назначение платежа",
    "has_payment_deadline": "срок платежа",
    "has_status": "статус",
    "has_responsible": "ответственный",
    "belongs_to": "принадлежит",
    "contains_operation_with": "операция с",
    "contains_operation": "содержит операцию",
    "has_operation_date": "дата операции",
    "has_operation_type": "тип операции",
    "has_operation_counterparty": "контрагент операции",
    "has_operation_amount": "сумма операции",
    "has_operation_purpose": "назначение операции",
    "approved_by": "согласовано",
    "requested_by": "заявитель",
    "has_requester": "заявитель",
    "has_approver": "согласующий",
    "has_bank_account": "банковский счет",
    "has_period_start": "начало периода",
    "has_period_end": "конец периода",
    "has_operation_count": "количество операций",
    "has_counterparty": "контрагент",
    "has_initiator": "инициатор",
    "has_department": "подразделение",
    "has_organization": "организация",
    "defines_role": "определяет роль",
    "contains_step": "содержит шаг",
    "performed_by": "исполнитель",
    "followed_by": "следующий шаг",
    "has_currency": "валюта",
}

METHOD_LABELS_RU = {
    "rule": "Правила и регулярные выражения",
    "rule_based": "Правила и регулярные выражения",
    "rule_based_fallback": "Резервный rule-based режим",
    "neural": "Языковая модель",
    "hybrid": "Гибридный режим",
}

HIDDEN_HUMAN_FIELDS = {
    # В JSON эти поля остаются, но в таблице сущностей их лучше не мешать с предметными данными.
    "_llm_base_url",
    "_neural_extraction_error",
    "operations",
}


def human_field_name(key: str) -> str:
    return FIELD_LABELS_RU.get(str(key), _humanize_technical_name(str(key)))


def human_relation_name(predicate: str) -> str:
    return RELATION_LABELS_RU.get(str(predicate), _humanize_technical_name(str(predicate)))


def human_document_type(document_type: str | None) -> str:
    return DOCUMENT_TYPE_LABELS_RU.get(str(document_type or "unknown"), str(document_type or "Неизвестный тип документа"))


def human_method(value: str | None) -> str:
    return METHOD_LABELS_RU.get(str(value or ""), str(value or ""))


def _humanize_technical_name(name: str) -> str:
    text = name.strip("_").replace("_", " ")
    return text[:1].upper() + text[1:]


def format_human_value(value: Any, field_key: str | None = None) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "да" if value else "нет"
    if field_key == "_extraction_method":
        return human_method(str(value))
    if isinstance(value, list):
        if not value:
            return "—"
        if all(isinstance(item, str) for item in value):
            return ", ".join(value)
        if all(isinstance(item, dict) for item in value):
            return f"{len(value)} записей"
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, dict):
        if not value:
            return "—"
        return json.dumps(value, ensure_ascii=False)
    text = str(value)
    return text if text.strip() else "—"


def iter_human_entities(entities: dict[str, Any], show_technical: bool = False) -> list[tuple[str, str, str]]:
    """Возвращает строки для человекочитаемой таблицы: (исходный_ключ, русская_метка, значение)."""
    rows: list[tuple[str, str, str]] = []
    for key, value in (entities or {}).items():
        if key in HIDDEN_HUMAN_FIELDS and not show_technical:
            continue
        if key.startswith("_") and key not in {"_extraction_method", "_llm_model"} and not show_technical:
            continue
        rows.append((key, human_field_name(key), format_human_value(value, key)))
    return rows


def get_document_number(result: dict[str, Any]) -> str | None:
    entities = result.get("entities") or {}
    number = entities.get("document_number") or entities.get("request_number")
    return str(number) if number not in (None, "") else None


def main_document_label(result: dict[str, Any]) -> str:
    doc_type = human_document_type(result.get("document_type"))
    number = get_document_number(result)
    if number:
        return f"{doc_type} № {number}"
    source = result.get("source_file")
    if source:
        return f"{doc_type}\n{Path(str(source)).name}"
    return doc_type


def looks_like_document_node(value: Any, result: dict[str, Any]) -> bool:
    """Понимает, что технический subject относится к текущему документу, и его надо слить с главным узлом."""
    if value is None:
        return False
    text = str(value).strip()
    if not text:
        return False

    source_file = str(result.get("source_file") or "")
    source_stem = Path(source_file).stem if source_file else ""
    doc_type = str(result.get("document_type") or "")
    number = get_document_number(result) or ""

    lowered = text.lower()
    if source_file and text == source_file:
        return True
    if source_stem and source_stem.lower() in lowered:
        return True
    if doc_type and lowered.startswith(doc_type.lower() + ":"):
        return True
    if number and number.lower() in lowered and (
        "записк" in lowered
        or "счет" in lowered
        or "счёт" in lowered
        or "платеж" in lowered
        or "платёж" in lowered
        or "выписк" in lowered
        or "заявк" in lowered
        or "регламент" in lowered
        or doc_type.lower() in lowered
    ):
        return True
    return False


def human_node_label(value: Any, result: dict[str, Any] | None = None) -> str:
    if value is None:
        return "—"
    text = str(value).strip()
    if not text:
        return "—"

    if result is not None and looks_like_document_node(text, result):
        return main_document_label(result)

    # invoice:154 -> Счет на оплату № 154
    match = re.match(r"^(invoice|payment_order|bank_statement|payment_request|financial_regulation|free_form_financial_note):(.+)$", text)
    if match:
        return f"{human_document_type(match.group(1))} № {match.group(2).strip()}"

    # operation:1 -> Операция 1 — Поступление, 27.08.2025
    # В таблицах ttk.Treeview переносы строк отображаются некрасиво, поэтому делаем одну строку.
    match = re.match(r"^operation:(\d+)$", text)
    if match:
        idx = int(match.group(1))
        if result is not None:
            operations = (result.get("entities") or {}).get("operations") or []
            if 1 <= idx <= len(operations) and isinstance(operations[idx - 1], dict):
                op = operations[idx - 1]
                details = []
                if op.get("operation_type"):
                    details.append(str(op.get("operation_type")))
                if op.get("date"):
                    details.append(str(op.get("date")))
                if details:
                    return f"Операция {idx} — {', '.join(details)}"
        return f"Операция {idx}"

    # step:1 / step_1 -> Шаг 1
    match = re.match(r"^step[:_](.+)$", text)
    if match:
        return f"Шаг {match.group(1).strip()}"

    # Красиво сокращаем заголовки служебных записок, если модель вернула полный заголовок.
    match = re.search(r"служебная записка.*?№\s*([A-Za-zА-Яа-я0-9_-]+)", text, flags=re.IGNORECASE)
    if match:
        return f"Служебная записка № {match.group(1)}"

    if text.endswith(".txt"):
        return f"Файл: {Path(text).name}"

    return text


def human_relations(relations: list[dict[str, Any]], result: dict[str, Any] | None = None) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for rel in relations or []:
        subject = rel.get("subject", "")
        predicate = rel.get("predicate", "")
        obj = rel.get("object", "")
        rows.append(
            {
                "subject": human_node_label(subject, result),
                "predicate": human_relation_name(str(predicate)),
                "object": human_node_label(obj, result),
                "raw_subject": str(subject),
                "raw_predicate": str(predicate),
                "raw_object": str(obj),
            }
        )
    return rows


def iter_human_operations(entities: dict[str, Any]) -> list[dict[str, str]]:
    """Возвращает операции банковской выписки в виде нормальной таблицы для интерфейса."""
    operations = (entities or {}).get("operations") or []
    rows: list[dict[str, str]] = []
    if not isinstance(operations, list):
        return rows

    for index, operation in enumerate(operations, start=1):
        if not isinstance(operation, dict):
            continue
        rows.append({
            "Номер": str(index),
            "Дата": format_human_value(operation.get("date")),
            "Тип операции": format_human_value(operation.get("operation_type")),
            "Контрагент": format_human_value(operation.get("counterparty")),
            "Сумма": format_human_value(operation.get("amount")),
            "Назначение": format_human_value(operation.get("purpose")),
        })
    return rows


def operation_graph_relations(result: dict[str, Any]) -> list[dict[str, str]]:
    """
    Делает человекочитаемую структуру операций для локального графа.
    Технический JSON не меняется: это только слой отображения.
    """
    entities = result.get("entities") or {}
    operations = entities.get("operations") or []
    if not isinstance(operations, list) or not operations:
        return []

    main = main_document_label(result)
    graph_rows: list[dict[str, str]] = []

    for index, operation in enumerate(operations, start=1):
        if not isinstance(operation, dict):
            continue
        op_id = f"operation:{index}"
        graph_rows.append({"subject": main, "predicate": "contains_operation", "object": op_id})

        if operation.get("date"):
            graph_rows.append({"subject": op_id, "predicate": "has_operation_date", "object": str(operation["date"])})
        if operation.get("operation_type"):
            graph_rows.append({"subject": op_id, "predicate": "has_operation_type", "object": str(operation["operation_type"])})
        if operation.get("counterparty"):
            graph_rows.append({"subject": op_id, "predicate": "has_operation_counterparty", "object": str(operation["counterparty"])})
        if operation.get("amount"):
            graph_rows.append({"subject": op_id, "predicate": "has_operation_amount", "object": str(operation["amount"])})
        if operation.get("purpose"):
            graph_rows.append({"subject": op_id, "predicate": "has_operation_purpose", "object": str(operation["purpose"])})

    return graph_rows
