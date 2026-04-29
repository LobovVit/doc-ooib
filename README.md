# Единый комплект: выгрузка схем + ER-диаграммы + встраивание в DOCX

Комплект состоит из трех частей:

1. `docker_exporter/` — выгрузка структуры схем PostgreSQL в `*.txt`
2. `diagram_generator/` — генерация ER-диаграмм (`.dot`, `.png`, `.svg`) по схемам
3. `docx_generator/` — актуализация `ЭБ_ПУД_ООИБ.docx` с обновлением перечней объектов БД и встраиванием диаграмм

## Поддерживаемые схемы

- `bra` → Администрирование доходов бюджета
- `bsp` → Анализатор платежей
- `rca` → Распределение бюджетных средств
- `ref` → НСИ
- `arp` → Отчетность
- `urs` → Документы прошлых лет

## Требования

### Для выгрузки схем и построения диаграмм
Нужен Docker:
```bash
docker --version
```

### Для генерации DOCX
Нужен Python и библиотека `python-docx`:
```bash
python3 -m pip install python-docx
```

## Переменные окружения PostgreSQL

```bash
export PGHOST=fk-eb-rms-dev-postgres.otr.ru
export PGPORT=5432
export PGDATABASE=rms_prodcopy
export PGUSER=rms_dba
export PGPASSWORD=Qwerty123
```

## Формат файлов приложений

Файлы `*.txt` формируются в выровненном виде:

```text
|table_name             |column_name            |data_type                  |is_nullable|column_default          |
|-----------------------|-----------------------|---------------------------|-----------|------------------------|
|application            |code                   |character varying          |NO         |                        |
```

## Быстрый сценарий

1. Положи шаблон `ЭБ_ПУД_ООИБ.docx` в корень комплекта.

## Пошаговый запуск

### 1. Выгрузка txt

```bash
cd docker_exporter
./scripts/export_schema_columns_docker.sh
```

### 2. Построение диаграмм

```bash
cd ../diagram_generator
python3 scripts/generate_all_schema_diagrams.py --output-dir output_combined
```

Будут созданы:
- `bra__objects.png`, `bra__types.png`
- `bsp__objects.png`, `bsp__types.png`
- ...
- same for `.svg` and `.dot`

### 3. Обновление DOCX и встраивание диаграмм

```bash
cd ../docx_generator
python3 -m pip install python-docx
python3 scripts/update_eb_pud_ooib_docx.py \
  --template ../ЭБ_ПУД_ООИБ.docx \
  --txt-dir ../docker_exporter/output \
  --diagrams-dir ../diagram_generator/output_combined \
  --output ../ЭБ_ПУД_ООИБ_актуализированный.docx
```

## Замечания по диаграммам

- Диаграммы строятся автоматически по:
  - составу колонок таблиц
  - внешним ключам
- Генерация выполняется через Docker:
  - `postgres:15` для чтения метаданных
  - `graphviz/graphviz` для рендеринга PNG/SVG
- Если между таблицами нет внешних ключей, стрелок может быть мало или не быть вовсе.