from __future__ import annotations

import json
import os
import re
from typing import Any

from src.extractor import ExtractionResult, FinancialDocumentExtractor


class NeuralExtractorError(RuntimeError):
    """Ошибка нейросетевого извлечения."""


class NeuralFinancialDocumentExtractor:
    """
    Извлечение знаний из финансовых документов с помощью языковой модели.

    Модуль использует OpenAI-compatible API. Поэтому можно подключать OpenAI,
    Groq, OpenRouter и других провайдеров с похожим интерфейсом.

    Основные переменные окружения:
    - LLM_API_KEY: ключ провайдера;
    - LLM_BASE_URL: адрес API, например https://api.groq.com/openai/v1;
    - LLM_MODEL: модель, например llama-3.1-8b-instant.

    Для совместимости также поддерживаются:
    - OPENAI_API_KEY;
    - OPENAI_MODEL.
    """

    def __init__(self, model: str | None = None, temperature: float = 0.0) -> None:
        self.api_key = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY")
        self.base_url = os.getenv("LLM_BASE_URL")
        self.model = model or os.getenv("LLM_MODEL") or os.getenv("OPENAI_MODEL") or "gpt-4o-mini"
        self.temperature = temperature

    def extract(self, text: str, source_file: str = "") -> ExtractionResult:
        if not self.api_key:
            raise NeuralExtractorError(
                "Не найден API-ключ языковой модели. "
                "Задайте LLM_API_KEY или OPENAI_API_KEY."
            )

        try:
            from openai import OpenAI
        except ImportError as exc:
            raise NeuralExtractorError("Не установлен пакет openai. Выполните: pip install openai") from exc

        client_kwargs = {"api_key": self.api_key}
        if self.base_url:
            client_kwargs["base_url"] = self.base_url
        client = OpenAI(**client_kwargs)

        prompt = self._build_prompt(text, source_file)

        try:
            content = self._call_model(client, prompt)
        except Exception as exc:
            raise NeuralExtractorError(f"Ошибка обращения к языковой модели: {exc}") from exc

        payload = self._parse_json(content)
        return self._payload_to_result(payload, source_file)

    def _call_model(self, client, prompt: str) -> str:
        messages = [
            {
                "role": "system",
                "content": (
                    "Ты модуль информационного извлечения из русскоязычных финансовых документов. "
                    "Верни только валидный JSON без markdown, комментариев и текста вокруг. "
                    "Не придумывай данные: если значения нет в тексте, используй null или пустой список."
                ),
            },
            {"role": "user", "content": prompt},
        ]

        try:
            response = client.chat.completions.create(
                model=self.model,
                temperature=self.temperature,
                response_format={"type": "json_object"},
                messages=messages,
            )
            return response.choices[0].message.content or "{}"
        except Exception:
            response = client.chat.completions.create(
                model=self.model,
                temperature=self.temperature,
                messages=messages,
            )
            return response.choices[0].message.content or "{}"

    def _build_prompt(self, text: str, source_file: str) -> str:
        return f"""
Проанализируй финансовый документ и извлеки знания из текста.

Источник: {source_file or "manual_input"}

Верни строго JSON следующего вида:

{{
  "document_type": "invoice | payment_order | bank_statement | payment_request | financial_regulation | free_form_financial_note | unknown",
  "entities": {{
    "document_number": null,
    "document_date": null,
    "supplier": null,
    "buyer": null,
    "payer": null,
    "receiver": null,
    "counterparty": null,
    "organization": null,
    "amount": null,
    "currency": null,
    "contract_number": null,
    "contract_date": null,
    "payment_purpose": null,
    "payment_deadline": null,
    "status": null,
    "responsible": null,
    "initiator": null,
    "department": null,
    "approval_route": null,
    "operations": []
  }},
  "relations": [
    {{"subject": "...", "predicate": "...", "object": "..."}}
  ],
  "process_steps": [
    {{"step_number": 1, "actor": "...", "action_text": "...", "condition": null}}
  ]
}}

Правила извлечения:

1. document_type выбери строго из списка:
   invoice, payment_order, bank_statement, payment_request, financial_regulation, free_form_financial_note, unknown.

2. entities должны содержать только данные, которые реально есть в документе.

3. amount возвращай строкой без пробелов и без валюты, например "125000,00".
   Валюту всегда записывай отдельно в currency.

4. currency возвращай как "RUB", "USD", "EUR". Если валюта не указана, используй null.

5. Если в тексте есть ФИО сотрудника, который подготовил, сообщил или инициировал документ, это initiator.
   Если рядом указано подразделение, это department, а не initiator.

6. Если организация оформляет документ или просит выполнить платеж, это organization или payer.
   Если платеж выполняется в пользу другой организации, это counterparty и/или receiver.
   Не записывай одну и ту же организацию одновременно в разные роли без основания из текста.

7. relations формируй как субъект-предикат-объект.
   Примеры:
   {{"subject": "invoice:154", "predicate": "has_supplier", "object": "ООО ..."}}
   {{"subject": "payment_request:Z-101", "predicate": "has_amount", "object": "125000,00 RUB"}}
   {{"subject": "financial_regulation:R-1", "predicate": "contains_step", "object": "step:1"}}

8. Для свободного финансового текста извлекай смысловые связи даже без явных меток.
   Например, если отдел закупок просит оплатить счет контрагента,
   нужно извлечь initiator, department, counterparty, amount, contract_number, payment_deadline.

9. Для финансовых регламентов и описаний процесса выделяй process_steps:
   номер шага, исполнитель, действие, условие.

10. Не добавляй комментарии, markdown, ```json и текст вокруг JSON.

Текст документа:
---
{text}
---
""".strip()

    def _parse_json(self, content: str) -> dict[str, Any]:
        content = content.strip()
        if content.startswith("```"):
            content = re.sub(r"^```(?:json)?", "", content, flags=re.IGNORECASE).strip()
            content = re.sub(r"```$", "", content).strip()

        try:
            return json.loads(content)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", content, flags=re.DOTALL)
            if not match:
                raise NeuralExtractorError("Модель вернула ответ без JSON.")
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError as exc:
                raise NeuralExtractorError("Не удалось разобрать JSON, возвращенный моделью.") from exc

    def _payload_to_result(self, payload: dict[str, Any], source_file: str) -> ExtractionResult:
        document_type = str(payload.get("document_type") or "unknown")
        entities = payload.get("entities") or {}
        relations = payload.get("relations") or []
        process_steps = payload.get("process_steps") or []

        if not isinstance(entities, dict):
            entities = {}
        if not isinstance(relations, list):
            relations = []
        if not isinstance(process_steps, list):
            process_steps = []

        entities["_extraction_method"] = "neural"
        entities["_llm_model"] = self.model
        if self.base_url:
            entities["_llm_base_url"] = self.base_url

        relations = [rel for rel in relations if isinstance(rel, dict)]
        process_steps = [step for step in process_steps if isinstance(step, dict)]

        return ExtractionResult(
            source_file=source_file,
            document_type=document_type,
            entities=entities,
            relations=self._normalize_relations(relations),
            process_steps=process_steps,
        )

    def _normalize_relations(self, relations: list[dict[str, Any]]) -> list[dict[str, str]]:
        normalized: list[dict[str, str]] = []
        for rel in relations:
            subject = rel.get("subject")
            predicate = rel.get("predicate")
            obj = rel.get("object")
            if subject and predicate and obj:
                normalized.append({"subject": str(subject), "predicate": str(predicate), "object": str(obj)})
        return normalized


class HybridFinancialDocumentExtractor:
    """
    Гибридный извлекатель: правила + языковая модель.

    Rule-based часть стабильно извлекает реквизиты из шаблонных документов.
    Нейросетевая часть помогает со свободным текстом, смысловыми связями
    и шагами процесса.

    Если API недоступен, гибридный режим не падает, а возвращает результат
    rule-based извлечения и записывает ошибку в entities.
    """

    def __init__(self, fallback_on_error: bool = True) -> None:
        self.rule_extractor = FinancialDocumentExtractor()
        self.neural_extractor = NeuralFinancialDocumentExtractor()
        self.fallback_on_error = fallback_on_error

    def extract(self, text: str, source_file: str = "") -> ExtractionResult:
        rule_result = self.rule_extractor.extract(text, source_file=source_file)

        try:
            neural_result = self.neural_extractor.extract(text, source_file=source_file)
        except Exception as exc:
            if not self.fallback_on_error:
                raise
            rule_result.entities["_extraction_method"] = "rule_based_fallback"
            rule_result.entities["_neural_extraction_error"] = str(exc)
            return rule_result

        return self._merge(rule_result, neural_result)

    def _merge(self, rule_result: ExtractionResult, neural_result: ExtractionResult) -> ExtractionResult:
        doc_type = rule_result.document_type if rule_result.document_type != "unknown" else neural_result.document_type

        merged_entities: dict[str, Any] = dict(neural_result.entities)
        for key, value in rule_result.entities.items():
            if value not in (None, "", [], {}):
                merged_entities[key] = value
        merged_entities["_extraction_method"] = "hybrid"

        merged_relations = self._merge_relations(rule_result.relations, neural_result.relations)
        merged_steps = neural_result.process_steps or rule_result.process_steps

        return ExtractionResult(
            source_file=rule_result.source_file or neural_result.source_file,
            document_type=doc_type,
            entities=merged_entities,
            relations=merged_relations,
            process_steps=merged_steps,
        )

    def _merge_relations(
        self,
        rule_relations: list[dict[str, str]],
        neural_relations: list[dict[str, str]],
    ) -> list[dict[str, str]]:
        seen: set[tuple[str, str, str]] = set()
        result: list[dict[str, str]] = []
        for rel in [*rule_relations, *neural_relations]:
            key = (rel.get("subject", ""), rel.get("predicate", ""), rel.get("object", ""))
            if all(key) and key not in seen:
                seen.add(key)
                result.append({"subject": key[0], "predicate": key[1], "object": key[2]})
        return result


def get_extractor(method: str = "rule"):
    method = (method or "rule").lower()
    if method == "rule":
        return FinancialDocumentExtractor()
    if method == "neural":
        return NeuralFinancialDocumentExtractor()
    if method == "hybrid":
        return HybridFinancialDocumentExtractor()
    raise ValueError("Метод извлечения должен быть одним из: rule, neural, hybrid")
