# Data Dictionary

The `PawsWell` database has 10 tables in MySQL 8.4. The DDL is in [`sql/migrations/001_init.sql`](../sql/migrations/001_init.sql), and the physical model is in [`diagrams/physical.png`](diagrams/physical.png).

Every table uses a surrogate integer key (`OwnerID`, `PetID`, and so on), assigned by the ETL starting at 1. The three junction tables (VisitTechnician, VisitService, Prescription) use composite primary keys. Foreign keys are named `Fk_<Table>_<Parent>` and CHECK constraints are named `Chk_<Table>_<Column>`.

| Table | Rows | Description |
|---|---:|---|
| [Owner](#owner) | 256 | A client who brings pets to the clinic |
| [Clinic](#clinic) | 4 | One of the four PawsWell locations |
| [Service](#service) | 54 | The service catalog: exams, vaccines, labs, procedures |
| [Medication](#medication) | 50 | Drugs that can be prescribed |
| [Pet](#pet) | 350 | An animal under the clinic's care |
| [Staff](#staff) | 32 | Veterinarians (12) and technicians (20) |
| [Visit](#visit) | 2,006 | One appointment for one pet on one date |
| [VisitTechnician](#visittechnician) | 4,016 | Junction: technicians who assisted on a visit |
| [VisitService](#visitservice) | 8,233 | Junction: services billed on a visit |
| [Prescription](#prescription) | 2,684 | Junction: medications prescribed on a visit |
| **Total** | **17,685** | |

Key: **PK** primary key, **FK** foreign key, **UQ** unique.

## Owner

| Column | Type | Null | Key | Notes |
|---|---|---|---|---|
| OwnerID | INT | NOT NULL | PK | |
| FirstName | VARCHAR(255) | NOT NULL | | |
| LastName | VARCHAR(255) | NOT NULL | | |
| PhoneNumberText | VARCHAR(15) | NOT NULL | | 10 digits, no formatting |
| EmailAddressText | VARCHAR(255) | NULL | | 18 owners never gave an email |
| StreetAddress | VARCHAR(255) | NOT NULL | | Latest address only |
| City | VARCHAR(50) | NOT NULL | | |
| State | CHAR(2) | NOT NULL | | |
| ZipCode | CHAR(10) | NULL | | Missing in the source for some owners |

## Clinic

| Column | Type | Null | Key | Notes |
|---|---|---|---|---|
| ClinicID | INT | NOT NULL | PK | |
| ClinicName | VARCHAR(50) | NOT NULL | | "PawsWell - " prefix removed |
| PhoneNumberText | VARCHAR(15) | NOT NULL | | |

## Service

| Column | Type | Null | Key | Notes |
|---|---|---|---|---|
| ServiceID | INT | NOT NULL | PK | |
| ServiceName | VARCHAR(255) | NOT NULL | | |
| ServiceType | VARCHAR(50) | NOT NULL | | Exam, Vaccine, Diagnostic, Treatment, Procedure, Dental, Surgery, End of Life |
| Cost | DECIMAL(7,2) | NOT NULL | | Current catalog price |

## Medication

| Column | Type | Null | Key | Notes |
|---|---|---|---|---|
| MedicationID | INT | NOT NULL | PK | |
| MedicationName | VARCHAR(255) | NOT NULL | | |
| Category | VARCHAR(50) | NOT NULL | | |
| Form | VARCHAR(50) | NOT NULL | | e.g. Tablet, Liquid, Injection, Chewable |
| Measurement | VARCHAR(5) | NOT NULL | | Dose unit: mg, mcg, mL, units or drops |
| MinDose | SMALLINT | NOT NULL | | |
| MaxDose | SMALLINT | NOT NULL | | |

CHECK `Chk_Medication_Min_Max_Dose`: `MinDose <= MaxDose`.

## Pet

| Column | Type | Null | Key | Notes |
|---|---|---|---|---|
| PetID | INT | NOT NULL | PK | |
| OwnerID | INT | NOT NULL | FK → Owner | |
| PetName | VARCHAR(255) | NOT NULL | | |
| DateOfBirth | DATE | NOT NULL | | |
| Sex | CHAR(2) | NOT NULL | | CHECK: `M`, `F` |
| Species | CHAR(3) | NOT NULL | | CHECK: `Dog`, `Cat` |
| Breed | VARCHAR(50) | NOT NULL | | Kept as text (see design notes) |
| InsuranceProvider | VARCHAR(50) | NULL | | NULL if uninsured |
| PolicyNumber | VARCHAR(30) | NULL | | NULL if uninsured |

A pet's natural key is owner + name + date of birth: one owner has two different cats named Lexi.

## Staff

| Column | Type | Null | Key | Notes |
|---|---|---|---|---|
| StaffID | INT | NOT NULL | PK | |
| ClinicID | INT | NOT NULL | FK → Clinic | Home clinic |
| FirstName | VARCHAR(255) | NOT NULL | | |
| LastName | VARCHAR(255) | NOT NULL | | |
| StaffType | CHAR(10) | NOT NULL | | CHECK: `Vet`, `Technician` |

## Visit

| Column | Type | Null | Key | Notes |
|---|---|---|---|---|
| VisitID | INT | NOT NULL | PK | |
| PetID | INT | NOT NULL | FK → Pet | |
| VetID | INT | NOT NULL | FK → Staff | The attending veterinarian |
| ClinicID | INT | NOT NULL | FK → Clinic | Where the visit happened |
| InvoiceNumber | INT | NOT NULL | UQ | The only identifier in the source data |
| VisitDate | DATE | NOT NULL | | |
| VisitType | CHAR(16) | NOT NULL | | CHECK: `Initial Visit`, `Wellness`, `Sick`, `Emergency`, `Surgery`, `Dental`, `End of Life Care` |
| PetWeightPounds | TINYINT | NOT NULL | | Weight at this visit |
| AmountPaid | DECIMAL(7,2) | NOT NULL | | CHECK: `>= 0`; 0 for unpaid visits |
| PaymentMethod | CHAR(6) | NULL | | CHECK: `Cash`, `Credit`, `Check`; NULL for unpaid visits |

The invoice total is not stored. It is `SUM(Quantity * PriceCharged)` over the visit's VisitService rows, which matches the source spreadsheet's total on all 2,006 invoices.

## VisitTechnician

| Column | Type | Null | Key | Notes |
|---|---|---|---|---|
| VisitID | INT | NOT NULL | PK, FK → Visit | |
| StaffID | INT | NOT NULL | PK, FK → Staff | A technician |

Every visit has 1 to 3 technicians.

## VisitService

| Column | Type | Null | Key | Notes |
|---|---|---|---|---|
| VisitID | INT | NOT NULL | PK, FK → Visit | |
| ServiceID | INT | NOT NULL | PK, FK → Service | |
| Quantity | TINYINT | NOT NULL | | CHECK: `> 0`; a service listed twice on a visit becomes Quantity 2 |
| PriceCharged | DECIMAL(7,2) | NOT NULL | | Unit price billed on this visit |

`PriceCharged` is stored separately from `Service.Cost` so a future catalog price change does not alter past invoices.

## Prescription

| Column | Type | Null | Key | Notes |
|---|---|---|---|---|
| VisitID | INT | NOT NULL | PK, FK → Visit | |
| MedicationID | INT | NOT NULL | PK, FK → Medication | |
| DoseAmount | SMALLINT | NOT NULL | | Unit comes from `Medication.Measurement` |
| Quantity | TINYINT | NOT NULL | | CHECK: `> 0` |

1,485 of 2,006 visits have at least one prescription.

## Design notes

- **Species, Breed and InsuranceProvider are text columns on Pet.** Breed → Species is a transitive dependency, so a strict 3NF design would move them to lookup tables. They were kept as attributes as a deliberate simplification.
- **Only each owner's current address is kept.** 22 owners moved during the period; keeping history would need a separate address table.
- **Visit keeps ClinicID** even though the vet's clinic is reachable through Staff, because it records where the visit actually happened.
