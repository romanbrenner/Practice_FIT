from __future__ import annotations

import csv
import json
import os
import sys
import traceback
from pathlib import Path
from typing import Any

import customtkinter as ctk
from tkinter import filedialog, messagebox, ttk

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None

try:
    from graphviz import Source
except ImportError:  # pragma: no cover
    Source = None

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.extractor import result_to_dict
from src.neural_extractor import NeuralExtractorError, get_extractor
from src.display_utils import (
    format_human_value,
    human_document_type,
    human_node_label,
    human_relation_name,
    human_relations,
    iter_human_entities,
    iter_human_operations,
    operation_graph_relations,
    looks_like_document_node,
    main_document_label,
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
    "rule": "Rule-based",
    "neural": "Neural",
    "hybrid": "Hybrid",
}

METHOD_HINTS = {
    "rule": "Правила и регулярные выражения. Работает без интернета и API-ключей.",
    "neural": "Языковая модель. Нужны LLM_API_KEY/OPENAI_API_KEY и, при необходимости, LLM_BASE_URL.",
    "hybrid": "Правила + языковая модель. Точные реквизиты берутся правилами, смысловые связи — LLM.",
}

RELATION_LABELS = {
    "has_supplier": "поставщик",
    "has_buyer": "покупатель",
    "has_amount": "сумма",
    "has_date": "дата",
    "based_on_contract": "договор",
    "has_payer": "плательщик",
    "has_receiver": "получатель",
    "has_purpose": "назначение",
    "has_payment_deadline": "срок платежа",
    "has_status": "статус",
    "has_responsible": "ответственный",
    "belongs_to": "принадлежит",
    "contains_operation_with": "операция с",
    "approved_by": "согласовано",
    "requested_by": "заявитель",
    "has_requester": "заявитель",
    "has_approver": "согласующий",
    "has_contract": "договор",
    "has_bank_account": "банковский счет",
    "has_period_start": "начало периода",
    "has_period_end": "конец периода",
    "has_operation_count": "количество операций",
    "has_counterparty": "контрагент",
    "has_initiator": "инициатор",
    "has_department": "подразделение",
    "has_organization": "организация",
    "contains_step": "содержит шаг",
    "performed_by": "исполнитель",
    "followed_by": "следующий шаг",
}


class FinanceExtractionDesktopApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("Финансовый NLP-прототип — desktop UI")
        self.geometry("1320x860")
        self.minsize(1100, 720)

        self.raw_dir = PROJECT_ROOT / "data" / "raw"
        self.output_dir = PROJECT_ROOT / "output"
        self.desktop_output_dir = self.output_dir / "desktop"
        self.desktop_output_dir.mkdir(parents=True, exist_ok=True)

        self.current_file: Path | None = None
        self.current_source_file = "manual_input.txt"
        self.current_result: dict[str, Any] | None = None
        self.current_graph_image_path: Path | None = None
        self.graph_photo = None

        self._build_layout()
        self.refresh_example_files()
        self.refresh_output_files()
        self._set_status("Готово. Выберите документ или вставьте текст вручную.")

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------
    def _build_layout(self) -> None:
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.sidebar = ctk.CTkFrame(self, width=310, corner_radius=0)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_rowconfigure(9, weight=1)

        self.main = ctk.CTkFrame(self, corner_radius=0)
        self.main.grid(row=0, column=1, sticky="nsew")
        self.main.grid_rowconfigure(0, weight=1)
        self.main.grid_columnconfigure(0, weight=1)

        title = ctk.CTkLabel(
            self.sidebar,
            text="Извлечение знаний\nиз финансовых документов",
            font=ctk.CTkFont(size=20, weight="bold"),
            justify="left",
        )
        title.grid(row=0, column=0, padx=18, pady=(18, 10), sticky="w")

        ctk.CTkLabel(self.sidebar, text="Метод извлечения", anchor="w").grid(
            row=1, column=0, padx=18, pady=(12, 4), sticky="ew"
        )
        self.method_var = ctk.StringVar(value="hybrid")
        self.method_menu = ctk.CTkOptionMenu(
            self.sidebar,
            values=list(METHOD_LABELS.keys()),
            variable=self.method_var,
            command=self.on_method_changed,
        )
        self.method_menu.grid(row=2, column=0, padx=18, pady=(0, 4), sticky="ew")
        self.method_hint = ctk.CTkLabel(
            self.sidebar,
            text=METHOD_HINTS["hybrid"],
            wraplength=260,
            justify="left",
            text_color="#cbd5e1",
        )
        self.method_hint.grid(row=3, column=0, padx=18, pady=(0, 10), sticky="w")

        ctk.CTkLabel(self.sidebar, text="Фильтр корпуса", anchor="w").grid(
            row=4, column=0, padx=18, pady=(10, 4), sticky="ew"
        )
        self.doc_type_label_var = ctk.StringVar(value=DOCUMENT_TYPE_LABELS["all"])
        self.doc_type_menu = ctk.CTkOptionMenu(
            self.sidebar,
            values=list(DOCUMENT_TYPE_LABELS.values()),
            variable=self.doc_type_label_var,
            command=lambda _: self.refresh_example_files(),
        )
        self.doc_type_menu.grid(row=5, column=0, padx=18, pady=(0, 8), sticky="ew")

        self.examples_list = self._create_listbox(self.sidebar, height=12)
        self.examples_list.grid(row=6, column=0, padx=18, pady=(0, 10), sticky="nsew")
        self.examples_list.bind("<<ListboxSelect>>", self.on_example_selected)
        self.sidebar.grid_rowconfigure(6, weight=1)

        self.open_file_button = ctk.CTkButton(
            self.sidebar,
            text="Выбрать .txt файл",
            command=self.choose_file,
        )
        self.open_file_button.grid(row=7, column=0, padx=18, pady=(6, 6), sticky="ew")

        self.process_button = ctk.CTkButton(
            self.sidebar,
            text="Обработать документ",
            command=self.process_current_document,
            fg_color="#16a34a",
            hover_color="#15803d",
        )
        self.process_button.grid(row=8, column=0, padx=18, pady=(4, 8), sticky="ew")

        self.utility_frame = ctk.CTkFrame(self.sidebar)
        self.utility_frame.grid(row=10, column=0, padx=18, pady=(8, 8), sticky="ew")
        self.utility_frame.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkButton(
            self.utility_frame,
            text="Обновить",
            command=self.refresh_all,
            width=120,
        ).grid(row=0, column=0, padx=5, pady=6, sticky="ew")
        ctk.CTkButton(
            self.utility_frame,
            text="Output",
            command=self.open_output_folder,
            width=120,
        ).grid(row=0, column=1, padx=5, pady=6, sticky="ew")

        self.status_box = ctk.CTkTextbox(self.sidebar, height=120, wrap="word")
        self.status_box.grid(row=11, column=0, padx=18, pady=(8, 18), sticky="ew")
        self.status_box.configure(state="disabled")

        self.tabs = ctk.CTkTabview(self.main)
        self.tabs.grid(row=0, column=0, padx=16, pady=16, sticky="nsew")

        for name in [
            "Документ",
            "Сущности",
            "Операции",
            "Отношения",
            "Шаги процесса",
            "JSON-отчет",
            "Граф знаний",
            "Файлы output",
        ]:
            self.tabs.add(name)

        self._build_document_tab()
        self._build_entities_tab()
        self._build_operations_tab()
        self._build_relations_tab()
        self._build_steps_tab()
        self._build_json_tab()
        self._build_graph_tab()
        self._build_output_tab()

    def _build_document_tab(self) -> None:
        tab = self.tabs.tab("Документ")
        tab.grid_rowconfigure(1, weight=1)
        tab.grid_columnconfigure(0, weight=1)

        self.document_info_label = ctk.CTkLabel(
            tab,
            text="Источник: ручной ввод",
            anchor="w",
            font=ctk.CTkFont(size=14, weight="bold"),
        )
        self.document_info_label.grid(row=0, column=0, padx=10, pady=(10, 6), sticky="ew")

        self.document_textbox = ctk.CTkTextbox(tab, wrap="word")
        self.document_textbox.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="nsew")
        self.document_textbox.insert(
            "1.0",
            "Выберите документ из корпуса, загрузите .txt файл или вставьте текст финансового документа вручную.",
        )

    def _build_entities_tab(self) -> None:
        tab = self.tabs.tab("Сущности")
        tab.grid_rowconfigure(1, weight=1)
        tab.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            tab,
            text="Извлеченные сущности и реквизиты документа",
            anchor="w",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=0, column=0, padx=10, pady=(10, 6), sticky="ew")
        self.entities_table = self._create_treeview(tab, columns=("field", "value"), headings=("Поле", "Значение"))
        self.entities_table.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="nsew")

    def _build_operations_tab(self) -> None:
        tab = self.tabs.tab("Операции")
        tab.grid_rowconfigure(1, weight=1)
        tab.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            tab,
            text="Операции, извлеченные из банковской выписки",
            anchor="w",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=0, column=0, padx=10, pady=(10, 6), sticky="ew")
        self.operations_table = self._create_treeview(
            tab,
            columns=("number", "date", "type", "counterparty", "amount", "purpose"),
            headings=("№", "Дата", "Тип операции", "Контрагент", "Сумма", "Назначение"),
        )
        self.operations_table.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="nsew")

    def _build_relations_tab(self) -> None:
        tab = self.tabs.tab("Отношения")
        tab.grid_rowconfigure(1, weight=1)
        tab.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            tab,
            text="Семантические связи в формате субъект — предикат — объект",
            anchor="w",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=0, column=0, padx=10, pady=(10, 6), sticky="ew")
        self.relations_table = self._create_treeview(
            tab,
            columns=("subject", "predicate", "object"),
            headings=("Субъект", "Связь", "Объект"),
        )
        self.relations_table.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="nsew")

    def _build_steps_tab(self) -> None:
        tab = self.tabs.tab("Шаги процесса")
        tab.grid_rowconfigure(1, weight=1)
        tab.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            tab,
            text="Шаги процесса, извлеченные из регламентов или свободных финансовых описаний",
            anchor="w",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=0, column=0, padx=10, pady=(10, 6), sticky="ew")
        self.steps_table = self._create_treeview(
            tab,
            columns=("step", "actor", "action", "condition"),
            headings=("Шаг", "Исполнитель", "Действие", "Условие"),
        )
        self.steps_table.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="nsew")

    def _build_json_tab(self) -> None:
        tab = self.tabs.tab("JSON-отчет")
        tab.grid_rowconfigure(1, weight=1)
        tab.grid_columnconfigure(0, weight=1)

        top = ctk.CTkFrame(tab)
        top.grid(row=0, column=0, padx=10, pady=(10, 6), sticky="ew")
        top.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            top,
            text="Полный JSON-результат по текущему документу",
            anchor="w",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=0, column=0, padx=8, pady=8, sticky="w")
        ctk.CTkButton(top, text="Сохранить JSON", command=self.save_current_json, width=150).grid(
            row=0, column=1, padx=8, pady=8, sticky="e"
        )

        self.json_textbox = ctk.CTkTextbox(tab, wrap="none")
        self.json_textbox.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="nsew")

    def _build_graph_tab(self) -> None:
        tab = self.tabs.tab("Граф знаний")
        tab.grid_rowconfigure(1, weight=1)
        tab.grid_columnconfigure(0, weight=1)

        top = ctk.CTkFrame(tab)
        top.grid(row=0, column=0, padx=10, pady=(10, 6), sticky="ew")
        top.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            top,
            text="Локальный граф знаний по текущему документу",
            anchor="w",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=0, column=0, padx=8, pady=8, sticky="w")
        ctk.CTkButton(top, text="Открыть PNG", command=self.open_current_graph, width=130).grid(
            row=0, column=1, padx=8, pady=8, sticky="e"
        )

        self.graph_frame = ctk.CTkScrollableFrame(tab)
        self.graph_frame.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="nsew")
        self.graph_frame.grid_columnconfigure(0, weight=1)
        self.graph_label = ctk.CTkLabel(
            self.graph_frame,
            text="После обработки документа здесь появится граф знаний.",
            justify="center",
        )
        self.graph_label.grid(row=0, column=0, padx=10, pady=20, sticky="nsew")

    def _build_output_tab(self) -> None:
        tab = self.tabs.tab("Файлы output")
        tab.grid_rowconfigure(1, weight=1)
        tab.grid_columnconfigure(0, weight=0)
        tab.grid_columnconfigure(1, weight=1)

        top = ctk.CTkFrame(tab)
        top.grid(row=0, column=0, columnspan=2, padx=10, pady=(10, 6), sticky="ew")
        top.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            top,
            text="Просмотр сохраненных JSON/CSV/DOT-отчетов",
            anchor="w",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=0, column=0, padx=8, pady=8, sticky="w")
        ctk.CTkButton(top, text="Обновить список", command=self.refresh_output_files, width=150).grid(
            row=0, column=1, padx=8, pady=8, sticky="e"
        )

        self.output_files_list = self._create_listbox(tab, height=25, width=42)
        self.output_files_list.grid(row=1, column=0, padx=(10, 6), pady=(0, 10), sticky="ns")
        self.output_files_list.bind("<<ListboxSelect>>", self.on_output_file_selected)

        self.output_preview = ctk.CTkTextbox(tab, wrap="none")
        self.output_preview.grid(row=1, column=1, padx=(6, 10), pady=(0, 10), sticky="nsew")

    # ------------------------------------------------------------------
    # Widgets helpers
    # ------------------------------------------------------------------
    def _create_listbox(self, parent, height: int = 10, width: int = 30):
        import tkinter as tk

        listbox = tk.Listbox(
            parent,
            height=height,
            width=width,
            bg="#111827",
            fg="#e5e7eb",
            selectbackground="#2563eb",
            selectforeground="#ffffff",
            highlightthickness=1,
            highlightbackground="#374151",
            borderwidth=0,
            activestyle="none",
            font=("Arial", 10),
        )
        return listbox

    def _create_treeview(self, parent, columns: tuple[str, ...], headings: tuple[str, ...]):
        style = ttk.Style()
        style.theme_use("default")
        style.configure(
            "Treeview",
            background="#111827",
            foreground="#e5e7eb",
            fieldbackground="#111827",
            rowheight=28,
            borderwidth=0,
        )
        style.configure(
            "Treeview.Heading",
            background="#1f2937",
            foreground="#ffffff",
            font=("Arial", 10, "bold"),
        )
        style.map("Treeview", background=[("selected", "#2563eb")])

        tree = ttk.Treeview(parent, columns=columns, show="headings")
        for col, heading in zip(columns, headings):
            tree.heading(col, text=heading)
            tree.column(col, width=220, minwidth=120, stretch=True)
        return tree

    # ------------------------------------------------------------------
    # File loading and processing
    # ------------------------------------------------------------------
    def on_method_changed(self, value: str) -> None:
        self.method_hint.configure(text=METHOD_HINTS.get(value, ""))

    def refresh_all(self) -> None:
        self.refresh_example_files()
        self.refresh_output_files()
        self._set_status("Списки файлов обновлены.")

    def refresh_example_files(self) -> None:
        self.examples_list.delete(0, "end")
        files = self._get_example_files()
        for file in files:
            self.examples_list.insert("end", file.name)

    def _get_selected_doc_type(self) -> str:
        label = self.doc_type_label_var.get()
        for key, value in DOCUMENT_TYPE_LABELS.items():
            if value == label:
                return key
        return "all"

    def _get_example_files(self) -> list[Path]:
        if not self.raw_dir.exists():
            return []
        files = sorted(self.raw_dir.glob("*.txt"))
        doc_type = self._get_selected_doc_type()
        if doc_type == "all":
            return files
        prefix = DOCUMENT_PREFIXES.get(doc_type)
        if not prefix:
            return files
        return [file for file in files if file.name.startswith(prefix)]

    def on_example_selected(self, _event=None) -> None:
        selection = self.examples_list.curselection()
        if not selection:
            return
        index = selection[0]
        files = self._get_example_files()
        if index >= len(files):
            return
        self.load_document(files[index])

    def choose_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Выберите текстовый финансовый документ",
            initialdir=str(PROJECT_ROOT),
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
        )
        if path:
            self.load_document(Path(path))

    def load_document(self, path: Path) -> None:
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            text = path.read_text(encoding="cp1251")
        except Exception as exc:
            messagebox.showerror("Ошибка чтения файла", str(exc))
            return

        self.current_file = path
        self.current_source_file = path.name
        self.document_textbox.delete("1.0", "end")
        self.document_textbox.insert("1.0", text)
        self.document_info_label.configure(text=f"Источник: {path}")
        self._set_status(f"Загружен документ: {path.name}")

    def process_current_document(self) -> None:
        text = self.document_textbox.get("1.0", "end").strip()
        if not text:
            messagebox.showwarning("Нет текста", "Сначала выберите файл или вставьте текст документа.")
            return

        method = self.method_var.get()
        source_file = self.current_source_file or "manual_input.txt"

        self._set_status(f"Обработка документа методом {method}...")
        self.update_idletasks()

        try:
            extractor = get_extractor(method)
            result = extractor.extract(text, source_file=source_file)
            payload = result_to_dict(result)
        except NeuralExtractorError as exc:
            self._set_status(f"Ошибка нейросетевого извлечения: {exc}")
            messagebox.showerror("Ошибка нейросетевого извлечения", str(exc))
            return
        except Exception as exc:
            self._set_status(f"Ошибка обработки: {exc}")
            messagebox.showerror("Ошибка обработки", f"{exc}\n\n{traceback.format_exc()}")
            return

        self.current_result = payload
        saved_files = self._save_current_result(payload, method)
        self._render_result(payload)
        self.refresh_output_files()

        self._set_status(
            "Документ обработан. "
            f"Тип: {human_document_type(payload.get('document_type'))}. "
            f"Сущностей: {len(payload.get('entities', {}))}. "
            f"Связей: {len(payload.get('relations', []))}. "
            f"Шагов: {len(payload.get('process_steps', []))}.\n"
            f"Файлы сохранены в: {saved_files['folder']}"
        )

    # ------------------------------------------------------------------
    # Rendering results
    # ------------------------------------------------------------------
    def _render_result(self, result: dict[str, Any]) -> None:
        self._fill_entities(result.get("entities") or {})
        self._fill_operations(result.get("entities") or {})
        self._fill_relations(result.get("relations") or [])
        self._fill_steps(result.get("process_steps") or [])
        self._fill_json(result)
        self._build_and_show_graph(result)
        self.tabs.set("Сущности")

    def _fill_entities(self, entities: dict[str, Any]) -> None:
        self.entities_table.delete(*self.entities_table.get_children())
        for _key, label, value in iter_human_entities(entities):
            self.entities_table.insert("", "end", values=(label, value))

    def _fill_operations(self, entities: dict[str, Any]) -> None:
        self.operations_table.delete(*self.operations_table.get_children())
        rows = iter_human_operations(entities)
        if not rows:
            return
        for row in rows:
            self.operations_table.insert(
                "",
                "end",
                values=(
                    row.get("Номер", ""),
                    row.get("Дата", ""),
                    row.get("Тип операции", ""),
                    row.get("Контрагент", ""),
                    row.get("Сумма", ""),
                    row.get("Назначение", ""),
                ),
            )

    def _fill_relations(self, relations: list[dict[str, Any]]) -> None:
        self.relations_table.delete(*self.relations_table.get_children())
        result = self.current_result or {}
        for rel in human_relations(relations, result):
            self.relations_table.insert(
                "",
                "end",
                values=(
                    rel.get("subject", ""),
                    rel.get("predicate", ""),
                    rel.get("object", ""),
                ),
            )

    def _fill_steps(self, steps: list[dict[str, Any]]) -> None:
        self.steps_table.delete(*self.steps_table.get_children())
        for step in steps:
            self.steps_table.insert(
                "",
                "end",
                values=(
                    step.get("step_number", ""),
                    format_human_value(step.get("actor")),
                    format_human_value(step.get("action_text", step.get("action", ""))),
                    format_human_value(step.get("condition")),
                ),
            )

    def _fill_json(self, result: dict[str, Any]) -> None:
        self.json_textbox.delete("1.0", "end")
        self.json_textbox.insert("1.0", json.dumps(result, ensure_ascii=False, indent=2))

    def _format_value(self, value: Any) -> str:
        return format_human_value(value)

    # ------------------------------------------------------------------
    # Saving and graph
    # ------------------------------------------------------------------
    def _safe_stem(self, name: str) -> str:
        stem = Path(name or "manual_input").stem
        safe = "".join(ch if ch.isalnum() or ch in "_-" else "_" for ch in stem)
        return safe or "document"

    def _save_current_result(self, result: dict[str, Any], method: str) -> dict[str, str]:
        source_file = result.get("source_file") or self.current_source_file or "manual_input.txt"
        stem = self._safe_stem(source_file)
        folder = self.desktop_output_dir
        folder.mkdir(parents=True, exist_ok=True)

        result_path = folder / f"{stem}_{method}_result.json"
        relations_path = folder / f"{stem}_{method}_relations.csv"
        steps_path = folder / f"{stem}_{method}_process_steps.csv"

        result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        self._write_csv(relations_path, result.get("relations") or [])
        self._write_csv(steps_path, result.get("process_steps") or [])

        return {
            "folder": str(folder),
            "result": str(result_path),
            "relations": str(relations_path),
            "steps": str(steps_path),
        }

    def _write_csv(self, path: Path, rows: list[dict[str, Any]]) -> None:
        if not rows:
            path.write_text("", encoding="utf-8")
            return
        fieldnames: list[str] = []
        seen: set[str] = set()
        for row in rows:
            for key in row.keys():
                if key not in seen:
                    fieldnames.append(key)
                    seen.add(key)
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)

    def save_current_json(self) -> None:
        if not self.current_result:
            messagebox.showinfo("Нет результата", "Сначала обработайте документ.")
            return
        path = filedialog.asksaveasfilename(
            title="Сохранить JSON-отчет",
            defaultextension=".json",
            filetypes=[("JSON", "*.json")],
            initialfile=f"{self._safe_stem(self.current_result.get('source_file', 'document'))}_result.json",
        )
        if not path:
            return
        Path(path).write_text(json.dumps(self.current_result, ensure_ascii=False, indent=2), encoding="utf-8")
        self._set_status(f"JSON сохранен: {path}")

    def _build_and_show_graph(self, result: dict[str, Any]) -> None:
        relations = result.get("relations") or []
        if not relations:
            self.current_graph_image_path = None
            self.graph_label.configure(
                text="Для выбранного документа не найдено отношений, поэтому граф построить нельзя.",
                image=None,
            )
            return

        stem = self._safe_stem(result.get("source_file", "document"))
        method = self.method_var.get()
        dot_path = self.desktop_output_dir / f"{stem}_{method}_graph.dot"
        png_base = self.desktop_output_dir / f"{stem}_{method}_graph"
        png_path = self.desktop_output_dir / f"{stem}_{method}_graph.png"

        dot_source = self._make_dot_source(result)
        dot_path.write_text(dot_source, encoding="utf-8")

        if Source is None:
            self.current_graph_image_path = None
            self.graph_label.configure(
                text=(
                    "Не установлен пакет graphviz. DOT-файл сохранен, но PNG не создан.\n"
                    f"DOT: {dot_path}"
                ),
                image=None,
            )
            return

        try:
            graph = Source(dot_source, format="png")
            graph.render(filename=str(png_base), cleanup=True)
        except Exception as exc:
            self.current_graph_image_path = None
            self.graph_label.configure(
                text=(
                    "Не удалось отрисовать PNG-граф. Проверьте, установлен ли системный Graphviz: "
                    "sudo apt install graphviz\n\n"
                    f"DOT сохранен: {dot_path}\nОшибка: {exc}"
                ),
                image=None,
            )
            return

        if not png_path.exists():
            self.current_graph_image_path = None
            self.graph_label.configure(text="PNG-граф не найден после рендера.", image=None)
            return

        self.current_graph_image_path = png_path
        self._show_graph_image(png_path)

    def _make_dot_source(self, result: dict[str, Any]) -> str:
        operation_relations = operation_graph_relations(result)
        if operation_relations:
            relations = [
            rel for rel in (result.get("relations") or [])
            if rel.get("predicate") not in {
                "contains_operation_with", "contains_operation",
                "has_operation_date", "has_operation_type",
                "has_operation_counterparty", "has_operation_amount",
                "has_operation_purpose",
            }
            ] + operation_relations
        else:
            relations = result.get("relations") or []

        lines = [
            "digraph KnowledgeGraph {",
            "  graph [rankdir=LR, bgcolor=\"transparent\", overlap=false, splines=true];",
            "  node [shape=box, style=\"rounded,filled\", fillcolor=\"#1f2937\", fontcolor=\"white\", color=\"#6b7280\", fontname=\"Arial\"];",
            "  edge [fontcolor=\"#111827\", color=\"#4b5563\", fontname=\"Arial\"];",
        ]

        used_nodes: set[str] = set()

        def node_id(label: str) -> str:
            import hashlib

            digest = hashlib.md5(str(label).encode("utf-8")).hexdigest()
            return f"node_{digest}"

        main_label = main_document_label(result)
        main_id = node_id("main_document")
        used_nodes.add(main_id)
        lines.append(f"  {main_id} [label=\"{self._escape_dot(main_label)}\", fillcolor=\"#374151\"];")

        for rel in relations:
            subject = rel.get("subject")
            predicate = rel.get("predicate")
            obj = rel.get("object")
            if not subject or not predicate or not obj:
                continue

            if looks_like_document_node(subject, result):
                subject_id = main_id
            else:
                subject_label = human_node_label(subject, result)
                subject_id = node_id(subject_label)
                if subject_id not in used_nodes:
                    lines.append(f"  {subject_id} [label=\"{self._escape_dot(subject_label)}\"];")
                    used_nodes.add(subject_id)

            object_label = human_node_label(obj, result)
            object_id = node_id(object_label)
            if object_id not in used_nodes:
                lines.append(f"  {object_id} [label=\"{self._escape_dot(object_label)}\"];")
                used_nodes.add(object_id)

            label = human_relation_name(str(predicate))
            lines.append(f"  {subject_id} -> {object_id} [label=\"{self._escape_dot(label)}\"];")

        lines.append("}")
        return "\n".join(lines)

    def _escape_dot(self, value: Any) -> str:
        text = "" if value is None else str(value)
        return text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")

    def _show_graph_image(self, path: Path) -> None:
        if Image is None:
            self.graph_label.configure(text=f"Граф создан: {path}\nПакет Pillow не установлен, превью недоступно.", image=None)
            return
        image = Image.open(path)
        max_width, max_height = 920, 560
        width, height = image.size
        scale = min(max_width / width, max_height / height, 1.0)
        display_size = (max(1, int(width * scale)), max(1, int(height * scale)))
        self.graph_photo = ctk.CTkImage(light_image=image, dark_image=image, size=display_size)
        self.graph_label.configure(text="", image=self.graph_photo)

    def open_current_graph(self) -> None:
        if not self.current_graph_image_path or not self.current_graph_image_path.exists():
            messagebox.showinfo("Граф не найден", "Сначала обработайте документ и постройте граф.")
            return
        self._open_path(self.current_graph_image_path)

    # ------------------------------------------------------------------
    # Output file browser
    # ------------------------------------------------------------------
    def refresh_output_files(self) -> None:
        if not hasattr(self, "output_files_list"):
            return
        self.output_files_list.delete(0, "end")
        files: list[Path] = []
        for folder in [self.output_dir, self.output_dir / "single", self.desktop_output_dir]:
            if folder.exists():
                files.extend(
                    sorted(
                        p for p in folder.iterdir()
                        if p.is_file() and p.suffix.lower() in {".json", ".csv", ".txt", ".dot"}
                    )
                )
        self._output_files = files
        for file in files:
            self.output_files_list.insert("end", str(file.relative_to(PROJECT_ROOT)))

    def on_output_file_selected(self, _event=None) -> None:
        selection = self.output_files_list.curselection()
        if not selection:
            return
        index = selection[0]
        files = getattr(self, "_output_files", [])
        if index >= len(files):
            return
        file = files[index]
        try:
            content = file.read_text(encoding="utf-8")
        except Exception as exc:
            content = f"Не удалось прочитать файл: {exc}"
        if len(content) > 120_000:
            content = content[:120_000] + "\n\n... файл обрезан для предпросмотра ..."
        self.output_preview.delete("1.0", "end")
        self.output_preview.insert("1.0", content)

    def open_output_folder(self) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._open_path(self.output_dir)

    def _open_path(self, path: Path) -> None:
        import shutil
        import subprocess

        path = Path(path)
        try:
            if sys.platform.startswith("linux"):
                opener = shutil.which("xdg-open")
                if not opener:
                    raise RuntimeError("В системе не найден xdg-open. Установите xdg-utils или откройте файл вручную.")

                completed = subprocess.run(
                    [opener, str(path)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    text=True,
                    timeout=5,
                )
                if completed.returncode != 0:
                    # Частая ситуация на Ubuntu без приложения по умолчанию для PNG.
                    # Тогда открываем хотя бы папку с файлом, чтобы пользователь мог увидеть PNG вручную.
                    if path.is_file() and path.parent.exists():
                        subprocess.Popen([opener, str(path.parent)])
                        messagebox.showinfo(
                            "PNG создан",
                            f"Не удалось открыть файл напрямую, поэтому открыта папка с PNG.\n\nФайл: {path}",
                        )
                    else:
                        raise RuntimeError(completed.stderr.strip() or "xdg-open не смог открыть путь")
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(path)])
            elif sys.platform.startswith("win"):
                os.startfile(str(path))  # type: ignore[attr-defined]
            else:
                messagebox.showinfo("Путь к файлу", str(path))
        except Exception as exc:
            messagebox.showerror("Не удалось открыть", f"{exc}\n\nПуть: {path}")

    # ------------------------------------------------------------------
    # Status
    # ------------------------------------------------------------------
    def _set_status(self, text: str) -> None:
        self.status_box.configure(state="normal")
        self.status_box.delete("1.0", "end")
        self.status_box.insert("1.0", text)
        self.status_box.configure(state="disabled")


def main() -> None:
    app = FinanceExtractionDesktopApp()
    app.mainloop()


if __name__ == "__main__":
    main()
