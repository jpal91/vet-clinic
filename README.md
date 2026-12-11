# PawsWell Veterinary Group: Data Modeling & Analytics

My final project for ISTA 431 (Data Warehousing and Analytics in the Cloud, Fall 2026). **Status: complete.**

PawsWell Veterinary Group is a **fictional** chain of four veterinary clinics in the Charlotte, NC area that opened in 2020. Like many small businesses, it tracks every visit in one big spreadsheet. Owner, pet and clinic details are copied onto every row, and staff have entered dates, names and addresses inconsistently.

This project takes that spreadsheet from a messy, unnormalized (0NF) log to a clean, 10-table MySQL database in third normal form, and uses SQL to answer business questions about revenue, unpaid invoices and patient care.

## Key findings

From 2,006 visits (January 2020 to September 2026):

- **$758,529.65 collected, $76,546.25 still outstanding.** 90% of invoices are paid in full, but 116 are completely unpaid ($55,529.00) and 87 are partially paid ($21,017.25).
- **Linda Lane is the busiest clinic**: 566 visits and $218,623.00 collected. Davis Drives is the smallest, with 410 visits and $152,998.60.
- **Sick visits are the most common type at every clinic**, but Dental and Surgery visits bring in the most per visit (about $1,070–$1,110 each, against about $220 for a wellness exam).
- **One service, Recheck Exam, has never been billed.** Fecal Exam is the most billed (709 visits).
- **119 of 350 pets have never had a wellness exam**, a ready-made reminder list.

The full set of queries and results is in [docs/queries.md](docs/queries.md).

## Pipeline

```
gen-data          →  data/PawsWell_Visits_0nf.xlsx         messy 0NF visit log
etl               →  data/PawsWell_Visits_normalized.xlsx  one sheet per 3NF table
                     sql/migrations/002_seed.sql            INSERT statements
MySQL 8.4         ←  sql/migrations/001_init.sql            DDL (tables, keys, CHECKs)
                     sql/migrations/002_seed.sql
                     sql/queries.sql                        business questions
```

1. **Generate** a synthetic 0NF workbook with realistic data-entry problems.
2. **Clean and normalize** it in Python (pandas): standardize dates, phone numbers and veterinarian names, split addresses, split packed cells into rows, and assign surrogate keys.
3. **Load** it into MySQL with primary, foreign, unique and CHECK constraints.
4. **Query** it to answer business questions.

## Project roadmap

- [x] **Synthetic data generator**: simulates each pet's visit history and writes the 0NF workbook
- [x] **Data cleaning**: standardize dates, names and phone numbers; flag missing values as NULL
- [x] **Normalization**: 0NF → 3NF, 10 tables
- [x] **Data models**: conceptual, logical and physical ERDs
- [x] **MySQL implementation**: DDL, data loading, and SELECT queries for business questions

### Future work

- **Star schema**: a reporting layer with a visit/service fact table and dimension tables
- **Dashboard**: revenue, service mix, vaccine compliance and client retention (e.g. Tableau Public)
- Lookup tables for species, breed and insurance provider, and owner address history

## Data model

The conceptual model has six entities with two many-to-many relationships. The logical model resolves them with junction entities and adds Medication with a third junction, Prescription, for ten entities in total.

| Logical model | Physical model |
|---|---|
| ![Logical model](docs/diagrams/logical.png) | ![Physical model](docs/diagrams/physical.png) |

| Table | Rows | | Table | Rows |
|---|---:|---|---|---:|
| Owner | 256 | | Visit | 2,006 |
| Clinic | 4 | | VisitService | 8,233 |
| Service | 54 | | VisitTechnician | 4,016 |
| Medication | 50 | | Prescription | 2,684 |
| Pet | 350 | | Staff | 32 |

17,685 rows in total. Every column, key and constraint is described in the [data dictionary](docs/data_dictionary.md). The [conceptual model](docs/diagrams/conceptual.png) and the editable draw.io sources are in [`docs/diagrams/`](docs/diagrams/).

The load was checked against the source: row counts match, and the services billed on every visit add up to the spreadsheet's invoice total on all 2,006 invoices.

## The data

All data is **synthetic**: no real clinics, people or pets. The generator simulates each pet's life as a timeline of events:

- an **initial visit** when the pet joins the clinic
- yearly **wellness exams**, with vaccines given only when they're due
- **dental cleanings** every couple of years for adult pets
- **spay/neuter** surgery around six months of age for most young pets
- random **sick** and **emergency** visits that become more frequent as pets age
- **end-of-life care** as the pet's final visit

Visit types, services and medications are configured in JSON (`data/visit_types.json`, `data/services.json`, `data/medications.json`). Each visit type defines how often it happens and which services and medications it's likely to include, with optional age, sex and species rules.

### Input: `data/PawsWell_Visits_0nf.xlsx`

| Sheet | Contents |
| --- | --- |
| `PawsWell_Visits` | The visit log: 2,006 visits, one row per visit, 25 columns |
| `Supplement_Clinics` | Each clinic's phone number, veterinarians and technicians |
| `Supplement_Services` | Service price list with category and species |
| `Supplement_Medications` | Medication list with category, form and dosage range |

The visit log is deliberately unnormalized and messy:

- No IDs except the invoice number. Every row repeats the owner, pet, clinic and vet details.
- Repeating groups in a single cell (services, prescriptions, technicians)
- Dates written in three different formats, and phone numbers in three
- 12 veterinarians' names written 36 different ways
- Missing emails and ZIP codes, and owners who change address
- Partially paid and unpaid invoices

### Output: `data/PawsWell_Visits_normalized.xlsx`

One sheet per table of the 3NF model, the same data that `002_seed.sql` loads into MySQL.

## Getting started

Requires Python 3.13+, [uv](https://docs.astral.sh/uv/), and Docker (or any MySQL 8.4 server).

The generated workbooks and `002_seed.sql` are committed, so you can skip straight to step 3 to load the database.

**1. Generate the 0NF workbook**

```bash
uv sync
uv run gen-data
```

The output is reproducible. The generator is seeded with `"PawsWell"` by default; set `FAKER_SEED` to get a different dataset:

```bash
FAKER_SEED=my-seed uv run gen-data
```

**2. Clean, normalize and write the seed script**

```bash
uv run etl
```

This writes `data/PawsWell_Visits_normalized.xlsx` and `sql/migrations/002_seed.sql`.

**3. Load MySQL**

```bash
docker run -d --name pawswell -e MYSQL_ROOT_PASSWORD=pawswell mysql:8.4
```

Wait a few seconds for the server to start, then create the schema and load the data:

```bash
docker exec -i pawswell mysql -uroot -ppawswell < sql/migrations/001_init.sql
```

```bash
docker exec -i pawswell mysql -uroot -ppawswell < sql/migrations/002_seed.sql
```

`001_init.sql` drops and recreates the `PawsWell` database, so it is safe to run again.

**4. Run the queries**

```bash
docker exec -i pawswell mysql -uroot -ppawswell -t PawsWell < sql/queries.sql
```

Or open a MySQL prompt with `docker exec -it pawswell mysql -uroot -ppawswell PawsWell` and run them one at a time.

## Repository layout

```
data/                       JSON config, name/breed lists, 0NF and normalized workbooks
docs/
├── data_dictionary.md      every table, column, key and constraint
├── queries.md              the ten queries, with results and findings
└── diagrams/               conceptual, logical and physical ERDs (PNG + draw.io)
sql/
├── migrations/
│   ├── 001_init.sql        DDL: database, tables, keys, CHECK constraints
│   └── 002_seed.sql        INSERTs generated by the ETL
└── queries.sql             business-question queries
src/vet_clinic/
├── data.py                 paths to data/ and sql/
├── gen_data/
│   ├── generator.py        simulation (Pet, Customer, Clinic, Visit) and the workbook writer
│   ├── utils.py            loaders and dataclasses for the JSON config
│   ├── providers.py        custom Faker providers (pets, vets, messy addresses)
│   └── faker_instance.py   shared, seeded Faker instance
└── etl/
    ├── etl.py              cleaning, normalization, and the workbook and SQL writers
    └── types.py            table dataclasses and parsing regexes
```

## Tools

- **Data generation and cleaning:** Python, Faker, pandas, openpyxl, uv
- **Database:** MySQL 8.4 (Docker)
- **Modeling:** draw.io

## Credits

Name and breed lists come from:

- https://github.com/chrisvogt/dog-breeds
- https://github.com/sindresorhus/dog-names
- https://github.com/amirachaudhry/cat-breeds/

## License

[MIT](LICENSE)
