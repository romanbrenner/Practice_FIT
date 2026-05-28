from __future__ import annotations

from pathlib import Path
import hashlib
import json
import os
import sys

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.neural_extractor import NeuralExtractorError, get_extractor
from src.extractor import result_to_dict
from src.display_utils import (
    human_document_type,
    human_field_name,
    human_method,
    human_node_label,
    human_relation_name,
    human_relations,
    iter_human_entities,
    iter_human_operations,
    operation_graph_relations,
    looks_like_document_node,
    main_document_label,
)


st.set_page_config(
    page_title="Финансовый NLP-прототип",
    page_icon="📄",
    layout="wide",
)

DOCUMENT_TYPE_LABELS = {
    "all": "Все типы документов",
    "invoice": "Счета на оплату",
    "payment_order": "Платежные поручения",
    "bank_statement": "Банковские выписки",
    "payment_request": "Заявки на оплату",
    "financial_regulation": "Финансовые регламенты",
    "free_form_financial_note": "Свободные финансовые записки",
}

DOCUMENT_PREFIXES = {
    "invoice": "invoice_",
    "payment_order": "payment_order_",
    "bank_statement": "bank_statement_",
    "payment_request": "payment_request_",
    "financial_regulation": "financial_regulation_",
    "free_form_financial_note": "free_form_financial_note_",
}

METHOD_LABELS = {
    "rule": "Rule-based: правила и регулярные выражения",
    "neural": "Neural: языковая модель",
    "hybrid": "Hybrid: правила + языковая модель",
}


def load_text_file(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def get_example_files(sample_dir: Path, document_type: str) -> list[Path]:
    if not sample_dir.exists():
        return []
    files = sorted(sample_dir.glob("*.txt"))
    if document_type == "all":
        return files
    prefix = DOCUMENT_PREFIXES.get(document_type)
    if not prefix:
        return files
    return [file for file in files if file.name.startswith(prefix)]


def show_entities(entities: dict):
    if not entities:
        st.info("Сущности не найдены.")
        return
    st.subheader("Сущности")
    rows = iter_human_entities(entities)
    if not rows:
        st.info("Нет предметных сущностей для отображения.")
        return
    st.dataframe(
        [{"Поле": label, "Значение": value} for _key, label, value in rows],
        use_container_width=True,
        hide_index=True,
    )
    with st.expander("Показать технические ключи сущностей"):
        st.json(entities)


def show_relations(relations: list, result: dict | None = None):
    if not relations:
        st.info("Отношения не найдены.")
        return
    st.subheader("Отношения")
    rows = human_relations(relations, result)
    st.dataframe(
        [
            {"Субъект": row["subject"], "Связь": row["predicate"], "Объект": row["object"]}
            for row in rows
        ],
        use_container_width=True,
        hide_index=True,
    )
    with st.expander("Показать техническое представление отношений"):
        st.json(relations)


def show_process_steps(process_steps: list):
    st.subheader("Шаги процесса")
    if not process_steps:
        st.info(
            "Для этого документа шаги процесса не найдены. Обычно они есть в финансовых регламентах "
            "или в свободных описаниях процесса согласования."
        )
        return
    for step in process_steps:
        with st.container(border=True):
            st.write(f"**Шаг:** {step.get('step_number', '-')}")
            st.write(f"**Исполнитель:** {step.get('actor', '-')}")
            st.write(f"**Действие:** {step.get('action_text') or step.get('action') or '-'}")
            condition = step.get("condition")
            if condition:
                st.write(f"**Условие:** {condition}")


def show_operations_if_exist(entities: dict):
    rows = iter_human_operations(entities)
    if not rows:
        return
    st.subheader("Операции по счету")
    st.dataframe(rows, use_container_width=True, hide_index=True)


def show_document_specific_hint(document_type: str):
    hints = {
        "bank_statement": (
            "Это банковская выписка. Для нее система извлекает операции по счету: дату, тип операции, "
            "контрагента, сумму и назначение платежа."
        ),
        "financial_regulation": (
            "Это финансовый регламент. Для него система извлекает сущности, роли, отношения и шаги бизнес-процесса."
        ),
        "invoice": (
            "Это счет на оплату. Для него система извлекает номер, дату, поставщика, покупателя, сумму, договор и срок оплаты."
        ),
        "payment_order": (
            "Это платежное поручение. Для него система извлекает плательщика, получателя, сумму, назначение платежа и статус."
        ),
        "payment_request": (
            "Это заявка на оплату. Для нее система извлекает заявителя, сумму, основание, статус и маршрут согласования."
        ),
        "free_form_financial_note": (
            "Это свободная финансовая записка. Она добавлена специально для нейросетевого режима: в ней меньше жестких меток, "
            "поэтому языковая модель лучше восстанавливает смысловые сущности, связи и шаги процесса."
        ),
    }
    if document_type in hints:
        st.info(hints[document_type])


def escape_dot_label(value) -> str:
    if value is None:
        return ""
    text = str(value)
    text = text.replace("\\", "\\\\")
    text = text.replace('"', '\\"')
    text = text.replace("\n", " ")
    return text


def make_node_id(value: str) -> str:
    hash_value = hashlib.md5(str(value).encode("utf-8")).hexdigest()
    return f"node_{hash_value}"


def relation_label(predicate: str) -> str:
    return human_relation_name(predicate)


def build_graphviz_dot(result: dict) -> str:
    # Для визуализации операций строим более подробный локальный граф,
    # чем технические связи в JSON. JSON при этом не меняется.
    operation_relations = operation_graph_relations(result)
    if operation_relations:
        relations = [
            rel for rel in result.get("relations", [])
            if rel.get("predicate") not in {
                "contains_operation_with", "contains_operation",
                "has_operation_date", "has_operation_type",
                "has_operation_counterparty", "has_operation_amount",
                "has_operation_purpose",
            }
        ] + operation_relations
    else:
        relations = result.get("relations", [])

    dot_lines = [
        "digraph KnowledgeGraph {",
        '  graph [rankdir=LR, bgcolor="transparent"];',
        '  node [shape=box, style="rounded,filled", fillcolor="#1f2937", fontcolor="white", color="#6b7280", fontname="Arial"];',
        '  edge [fontcolor="#d1d5db", color="#9ca3af", fontname="Arial"];',
    ]

    main_label = main_document_label(result)
    main_node_id = make_node_id("main_document")
    dot_lines.append(
        f'  {main_node_id} [label="{escape_dot_label(main_label)}", fillcolor="#374151"];'
    )

    if not relations:
        dot_lines.append("}")
        return "\n".join(dot_lines)

    used_nodes = {main_node_id}
    for relation in relations:
        subject = relation.get("subject", "")
        predicate = relation.get("predicate", "")
        obj = relation.get("object", "")
        if not subject or not obj:
            continue

        if looks_like_document_node(subject, result):
            subject_id = main_node_id
        else:
            subject_label = human_node_label(subject, result)
            subject_id = make_node_id(subject_label)
            if subject_id not in used_nodes:
                dot_lines.append(f'  {subject_id} [label="{escape_dot_label(subject_label)}"];')
                used_nodes.add(subject_id)

        object_label = human_node_label(obj, result)
        object_id = make_node_id(object_label)
        if object_id not in used_nodes:
            dot_lines.append(f'  {object_id} [label="{escape_dot_label(object_label)}"];')
            used_nodes.add(object_id)

        dot_lines.append(
            f'  {subject_id} -> {object_id} [label="{escape_dot_label(relation_label(predicate))}"];'
        )

    dot_lines.append("}")
    return "\n".join(dot_lines)


def show_knowledge_graph(result: dict):
    st.subheader("Граф знаний по документу")
    relations = result.get("relations", [])
    if not relations:
        st.info("Для выбранного документа не найдено отношений, поэтому граф построить нельзя.")
        return
    dot_graph = build_graphviz_dot(result)
    st.graphviz_chart(dot_graph, use_container_width=True)
    with st.expander("Показать DOT-представление графа"):
        st.code(dot_graph, language="dot")


def run_extraction(text: str, source_file: str, method: str):
    extractor = get_extractor(method)
    result = extractor.extract(text, source_file=source_file)
    return result_to_dict(result)


def main():
    st.title("Прототип извлечения знаний из финансовых документов")
    st.write(
        "Выберите пример из корпуса, загрузите .txt файл или вставьте текст вручную. "
        "Система определит тип документа, извлечет сущности, отношения, шаги процесса и построит граф знаний."
    )

    method_label = st.selectbox(
        "Метод извлечения",
        list(METHOD_LABELS.values()),
        index=0,
    )
    method = next(key for key, value in METHOD_LABELS.items() if value == method_label)

    if method in {"neural", "hybrid"}:
        if os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY"):
            st.success("Нейросетевой режим доступен: API-ключ языковой модели найден.")
        else:
            st.warning(
                "Для режима Neural нужен LLM_API_KEY или OPENAI_API_KEY. В режиме Hybrid при отсутствии ключа система "
                "вернется к rule-based извлечению и покажет причину в JSON."
            )

    sample_dir = PROJECT_ROOT / "data" / "raw"
    st.divider()

    input_mode = st.radio(
        "Выберите способ ввода документа",
        ["Выбрать пример из корпуса", "Загрузить .txt файл", "Вставить текст вручную"],
        horizontal=True,
    )

    text = ""
    source_file = "manual_input.txt"

    if input_mode == "Выбрать пример из корпуса":
        selected_doc_type_label = st.selectbox("Выберите тип документов", list(DOCUMENT_TYPE_LABELS.values()))
        selected_doc_type = next(key for key, value in DOCUMENT_TYPE_LABELS.items() if value == selected_doc_type_label)
        example_files = get_example_files(sample_dir, selected_doc_type)

        if not example_files:
            st.warning("Файлы корпуса не найдены. Сначала запустите: `python3 run_pipeline.py --force-generate`")
            return

        selected_file_name = st.selectbox("Выберите документ из корпуса", [file.name for file in example_files])
        selected_path = sample_dir / selected_file_name
        text = load_text_file(selected_path)
        source_file = selected_file_name

        with st.expander("Показать текст выбранного документа", expanded=False):
            st.text_area("Текст документа", text, height=350, disabled=True)

    elif input_mode == "Загрузить .txt файл":
        uploaded_file = st.file_uploader("Загрузите текстовый файл", type=["txt"])
        if uploaded_file is not None:
            text = uploaded_file.read().decode("utf-8")
            source_file = uploaded_file.name
            with st.expander("Показать текст загруженного документа", expanded=False):
                st.text_area("Текст документа", text, height=350, disabled=True)

    elif input_mode == "Вставить текст вручную":
        text = st.text_area(
            "Вставьте текст финансового документа",
            height=350,
            placeholder=(
                "Например:\n"
                "Служебная записка по финансовому вопросу. Иванов И.И. просит оплатить ООО «ФинСервис» "
                "125 000 RUB по договору № F-801. Руководитель проверяет обоснование, финансовый менеджер "
                "проверяет лимит, главный бухгалтер проверяет реквизиты."
            ),
        )
        source_file = "manual_input.txt"

    st.divider()

    if st.button("Извлечь информацию", type="primary"):
        if not text.strip():
            st.warning("Сначала выберите документ, загрузите файл или вставьте текст.")
            return

        try:
            result = run_extraction(text, source_file, method)
        except NeuralExtractorError as exc:
            st.error(str(exc))
            return
        except Exception as exc:
            st.error(f"Ошибка обработки документа: {exc}")
            return

        document_type = result.get("document_type", "unknown")
        entities = result.get("entities", {})
        relations = result.get("relations", [])
        process_steps = result.get("process_steps", [])

        st.success("Документ обработан.")
        st.subheader("Тип документа")
        st.code(human_document_type(document_type))
        show_document_specific_hint(document_type)

        left_col, right_col = st.columns(2)
        with left_col:
            show_entities(entities)
            show_operations_if_exist(entities)
        with right_col:
            show_relations(relations, result)
            show_process_steps(process_steps)

        st.divider()
        show_knowledge_graph(result)

        st.divider()
        st.subheader("Полный JSON-результат")
        st.json(result)

        json_bytes = json.dumps(result, ensure_ascii=False, indent=2).encode("utf-8")
        st.download_button(
            label="Скачать результат в JSON",
            data=json_bytes,
            file_name=f"{Path(source_file).stem}_{method}_extraction_result.json",
            mime="application/json",
        )


if __name__ == "__main__":
    main()
