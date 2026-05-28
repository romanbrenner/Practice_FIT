from __future__ import annotations

import random
from pathlib import Path
from datetime import date, timedelta

RANDOM_SEED = 42
random.seed(RANDOM_SEED)

DEFAULT_COUNTS = {
    'invoice': 60,
    'payment_order': 50,
    'bank_statement': 30,
    'payment_request': 30,
    'financial_regulation': 20,
    'free_form_financial_note': 20,
}

CORPUS_MANIFEST = 'corpus_manifest.json'

SUPPLIERS = [
    'ООО «ФинСервис»', 'АО «Северный капитал»', 'ООО «ПромРасчет»',
    'ООО «Вектор Финанс»', 'АО «Городские системы»', 'ООО «Бизнес Ресурс»',
    'ООО «ТехИнвест»', 'АО «Сибирская логистика»', 'ООО «Альфа Поставка»',
    'ООО «Контур Партнер»'
]

BUYERS = [
    'ООО «Альфа»', 'ООО «Бета Трейд»', 'АО «Гамма Групп»',
    'ООО «Дельта Сервис»', 'ООО «Орион»', 'АО «Норд Финанс»',
    'ООО «Сириус»', 'ООО «Прайм Системс»', 'АО «Каскад»', 'ООО «Ритм»'
]

BANKS = [
    'ПАО Сбербанк', 'Банк ВТБ (ПАО)', 'АО Альфа-Банк', 'ПАО Банк «ФК Открытие»',
    'АО «ТБанк»', 'ПАО Росбанк'
]

ROLES = [
    'инициатор платежа', 'финансовый менеджер', 'главный бухгалтер',
    'казначей', 'руководитель подразделения', 'финансовый директор'
]

SERVICES = [
    'консультационные услуги', 'лицензия на программное обеспечение', 'поставка оборудования',
    'техническая поддержка', 'маркетинговые услуги', 'аренда серверных мощностей',
    'услуги интеграции', 'обслуживание информационной системы', 'обучение сотрудников',
    'поставка расходных материалов'
]

CURRENCIES = ['RUB', 'RUB', 'RUB', 'USD', 'EUR']


def rand_date(start: date, end: date) -> date:
    delta = (end - start).days
    return start + timedelta(days=random.randint(0, delta))


def fmt_date(d: date) -> str:
    return d.strftime('%d.%m.%Y')


def inn() -> str:
    return ''.join(str(random.randint(0, 9)) for _ in range(10))


def kpp() -> str:
    return ''.join(str(random.randint(0, 9)) for _ in range(9))


def rs() -> str:
    return ''.join(str(random.randint(0, 9)) for _ in range(20))


def bik() -> str:
    return ''.join(str(random.randint(0, 9)) for _ in range(9))


def money(currency: str) -> tuple[str, float]:
    if currency == 'RUB':
        val = round(random.uniform(15000, 980000), 2)
    else:
        val = round(random.uniform(800, 25000), 2)
    raw = f'{val:,.2f}'.replace(',', ' ').replace('.', ',')
    return raw, val


def invoice_text(idx: int) -> str:
    supplier = random.choice(SUPPLIERS)
    buyer = random.choice(BUYERS)
    d = rand_date(date(2025, 1, 1), date(2026, 4, 1))
    contract_d = d - timedelta(days=random.randint(5, 50))
    currency = random.choice(CURRENCIES)
    amount_s, _ = money(currency)
    service = random.choice(SERVICES)
    bank = random.choice(BANKS)
    return f"""СЧЕТ НА ОПЛАТУ № {1000 + idx} от {fmt_date(d)}

Поставщик: {supplier}
ИНН {inn()} КПП {kpp()}
Р/с {rs()} в {bank}
БИК {bik()}

Покупатель: {buyer}
ИНН {inn()} КПП {kpp()}

Основание: договор № {200 + idx} от {fmt_date(contract_d)}
Предмет оплаты: {service}
Сумма к оплате: {amount_s} {currency}
Срок оплаты: до {fmt_date(d + timedelta(days=random.randint(3, 20)))}
Комментарий: оплата производится в соответствии с условиями договора и спецификацией.
"""


def payment_order_text(idx: int) -> str:
    payer = random.choice(BUYERS)
    receiver = random.choice(SUPPLIERS)
    d = rand_date(date(2025, 3, 1), date(2026, 4, 5))
    currency = random.choice(CURRENCIES)
    amount_s, _ = money(currency)
    bank = random.choice(BANKS)
    service = random.choice(SERVICES)
    return f"""ПЛАТЕЖНОЕ ПОРУЧЕНИЕ № {3000 + idx}
Дата: {fmt_date(d)}
Вид платежа: электронно

Плательщик: {payer}
ИНН {inn()} КПП {kpp()}
Банк плательщика: {bank}

Получатель: {receiver}
ИНН {inn()} КПП {kpp()}
Банк получателя: {random.choice(BANKS)}

Сумма: {amount_s} {currency}
Назначение платежа: Оплата за {service} по договору № {500 + idx} от {fmt_date(d - timedelta(days=random.randint(20, 90)))} без НДС.
Статус: исполнено
Ответственный: {random.choice(ROLES)}
"""


def statement_text(idx: int) -> str:
    company = random.choice(BUYERS)
    d = rand_date(date(2025, 6, 1), date(2026, 4, 10))
    operations = []
    for op_idx in range(random.randint(3, 6)):
        op_date = d + timedelta(days=op_idx)
        counterparty = random.choice(SUPPLIERS + BUYERS)
        currency = 'RUB'
        amount_s, _ = money(currency)
        kind = random.choice(['Поступление', 'Списание'])
        purpose = random.choice(SERVICES)
        operations.append(
            f"{fmt_date(op_date)} | {kind} | Контрагент: {counterparty} | Сумма: {amount_s} {currency} | Назначение: {purpose}"
        )
    return f"""БАНКОВСКАЯ ВЫПИСКА № {7000 + idx}
Организация: {company}
Расчетный счет: {rs()}
Период: с {fmt_date(d)} по {fmt_date(d + timedelta(days=len(operations)-1))}

Операции:
""" + '\n'.join(operations) + '\n'


def payment_request_text(idx: int) -> str:
    department = random.choice(['отдел закупок', 'IT-отдел', 'отдел маркетинга', 'административный отдел', 'производственный отдел'])
    initiator = random.choice(['Иванов И.И.', 'Петров П.П.', 'Сидоров А.А.', 'Кузнецова Е.В.', 'Смирнова О.Н.'])
    supplier = random.choice(SUPPLIERS)
    d = rand_date(date(2025, 8, 1), date(2026, 4, 15))
    currency = 'RUB'
    amount_s, _ = money(currency)
    service = random.choice(SERVICES)
    return f"""ЗАЯВКА НА ОПЛАТУ № Z-{9000 + idx}
Дата создания: {fmt_date(d)}
Подразделение: {department}
Инициатор: {initiator}
Контрагент: {supplier}
Основание оплаты: {service} по счету № {1100 + idx}
Сумма к согласованию: {amount_s} {currency}
Срок платежа: {fmt_date(d + timedelta(days=random.randint(1, 10)))}
Маршрут согласования: руководитель подразделения -> финансовый менеджер -> главный бухгалтер -> финансовый директор
Статус: на согласовании
"""


def regulation_text(idx: int) -> str:
    deadline = random.choice(['1 рабочего дня', '2 рабочих дней', '3 рабочих дней'])
    limit = random.choice(['100 000 рублей', '300 000 рублей', '500 000 рублей'])
    return f"""ФИНАНСОВЫЙ РЕГЛАМЕНТ № R-{100 + idx}
Название: Порядок согласования и исполнения платежей

1. Инициатор платежа формирует заявку на оплату в учетной системе и прикладывает подтверждающие документы.
2. Руководитель подразделения проверяет обоснование расхода и согласует заявку в течение {deadline}.
3. Финансовый менеджер проверяет бюджетную статью, лимит и корректность реквизитов контрагента.
4. Если сумма платежа превышает {limit}, заявка передается финансовому директору для дополнительного согласования.
5. Главный бухгалтер проверяет налоговые реквизиты, основание платежа и наличие договора.
6. Казначей формирует платежное поручение и отправляет его в банк после получения всех согласований.
7. После исполнения платежа казначей фиксирует статус оплаты, а финансовый менеджер обновляет реестр обязательств.
8. При обнаружении ошибки в реквизитах заявка возвращается инициатору платежа на доработку.
"""


def free_form_financial_note_text(idx: int) -> str:
    """Свободное описание финансовой ситуации без жестких полей.

    Такие документы нужны для проверки нейросетевого модуля: rule-based подход
    извлечет из них меньше данных, а языковая модель сможет восстановить смысловые
    связи из обычного текста.
    """
    company = random.choice(BUYERS)
    supplier = random.choice(SUPPLIERS)
    initiator = random.choice(['Иванов И.И.', 'Петров П.П.', 'Сидоров А.А.', 'Кузнецова Е.В.', 'Смирнова О.Н.'])
    department = random.choice(['IT-отдел', 'отдел маркетинга', 'административный отдел', 'отдел закупок'])
    d = rand_date(date(2025, 9, 1), date(2026, 4, 15))
    currency = 'RUB'
    amount_s, _ = money(currency)
    service = random.choice(SERVICES)
    contract_num = f'F-{800 + idx}'
    deadline = fmt_date(d + timedelta(days=random.randint(3, 14)))
    return f"""СЛУЖЕБНАЯ ЗАПИСКА ПО ФИНАНСОВОМУ ВОПРОСУ № N-{1200 + idx}

{fmt_date(d)} сотрудник {initiator} из подразделения {department} сообщил, что для компании {company} необходимо провести оплату в пользу {supplier}. Оплата связана с услугой: {service}. Основанием является договор № {contract_num}, заключенный ранее с указанным контрагентом.

Сумма платежа составляет {amount_s} {currency}. Желательный срок исполнения платежа — {deadline}. До оплаты руководитель подразделения должен подтвердить необходимость расхода, финансовый менеджер должен проверить бюджетный лимит, а главный бухгалтер — корректность реквизитов и основания платежа. Если сумма окажется выше внутреннего лимита, документ нужно дополнительно направить финансовому директору.

После согласования казначей должен подготовить платежное поручение и зафиксировать статус операции в реестре обязательств.
"""


def corpus_exists(output_dir: str | Path, counts: dict[str, int] | None = None) -> tuple[bool, dict[str, int]]:
    """Проверяет, что корпус уже создан в нужном количестве.

    Проверка идет не только по наличию папки, а по количеству .txt файлов
    каждого типа. Так программа не будет зря перегенерировать данные,
    но и не примет пустую папку за готовый корпус.
    """
    output_path = Path(output_dir)
    counts = counts or DEFAULT_COUNTS
    details: dict[str, int] = {}

    if not output_path.exists():
        return False, details

    for doc_type, expected_count in counts.items():
        actual_count = len(list(output_path.glob(f'{doc_type}_*.txt')))
        details[doc_type] = actual_count
        if actual_count < expected_count:
            return False, details

    return True, details


def generate_corpus(
    output_dir: str | Path,
    counts: dict[str, int] | None = None,
    overwrite: bool = False,
) -> dict[str, int]:
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    counts = counts or DEFAULT_COUNTS

    if not overwrite:
        exists, details = corpus_exists(output_path, counts)
        if exists:
            return details

    generators = {
        'invoice': invoice_text,
        'payment_order': payment_order_text,
        'bank_statement': statement_text,
        'payment_request': payment_request_text,
        'financial_regulation': regulation_text,
        'free_form_financial_note': free_form_financial_note_text,
    }

    for doc_type, count in counts.items():
        for idx in range(1, count + 1):
            text = generators[doc_type](idx)
            filename = output_path / f'{doc_type}_{idx:03d}.txt'
            filename.write_text(text, encoding='utf-8')

    manifest = {
        'counts': counts,
        'total_documents': sum(counts.values()),
        'note': 'Синтетический корпус финансовых документов для учебной практики.',
    }
    import json
    (output_path / CORPUS_MANIFEST).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8'
    )

    return counts


if __name__ == '__main__':
    base = Path(__file__).resolve().parents[1] / 'data' / 'raw'
    stats = generate_corpus(base)
    print('Generated corpus:')
    for name, count in stats.items():
        print(f'  {name}: {count}')
