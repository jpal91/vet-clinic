DROP DATABASE IF EXISTS PawsWell;
CREATE DATABASE PawsWell;

CREATE TABLE PawsWell.Owner (
    OwnerID INT NOT NULL PRIMARY KEY,
    FirstName VARCHAR(255) NOT NULL,
    LastName VARCHAR(255) NOT NULL,
    PhoneNumberText VARCHAR(15) NOT NULL,
    EmailAddressText VARCHAR(255),
    StreetAddress VARCHAR(255) NOT NULL,
    City VARCHAR(50) NOT NULL,
    State CHAR(2) NOT NULL,
    ZipCode CHAR(10)
);

CREATE TABLE PawsWell.Clinic (
    ClinicID INT NOT NULL PRIMARY KEY,
    ClinicName VARCHAR(50) NOT NULL,
    PhoneNumberText VARCHAR(15) NOT NULL
);

CREATE TABLE PawsWell.Service (
    ServiceID INT NOT NULL PRIMARY KEY,
    ServiceName VARCHAR(255) NOT NULL,
    ServiceType VARCHAR(50) NOT NULL,
    Cost DECIMAL(7,2) NOT NULL
);

CREATE TABLE PawsWell.Medication (
    MedicationID INT NOT NULL PRIMARY KEY,
    MedicationName VARCHAR(255) NOT NULL,
    Category VARCHAR(50) NOT NULL,
    Form VARCHAR(50) NOT NULL,
    Measurement VARCHAR(5) NOT NULL,
    MinDose SMALLINT NOT NULL,
    MaxDose SMALLINT NOT NULL,

    CONSTRAINT Chk_Medication_Min_Max_Dose
        CHECK (MinDose <= MaxDose)
);

CREATE TABLE PawsWell.Pet (
    PetID INT NOT NULL PRIMARY KEY,
    OwnerID INT NOT NULL,
    PetName VARCHAR(255) NOT NULL,
    DateOfBirth DATE NOT NULL,
    Sex CHAR(2) NOT NULL,
    Species CHAR(3) NOT NULL,
    Breed VARCHAR(50) NOT NULL,
    InsuranceProvider VARCHAR(50),
    PolicyNumber VARCHAR(30),

    CONSTRAINT Chk_Pet_Sex
        CHECK (Sex in ('M', 'F')),

    CONSTRAINT Chk_Pet_Species
        CHECK (Species in ('Dog', 'Cat')),

    CONSTRAINT Fk_Pet_Owner
        FOREIGN KEY (OwnerID)
        REFERENCES PawsWell.Owner (OwnerID)
);

CREATE TABLE PawsWell.Staff (
    StaffID INT NOT NULL PRIMARY KEY,
    ClinicID INT NOT NULL,
    FirstName VARCHAR(255) NOT NULL,
    LastName VARCHAR(255) NOT NULL,
    StaffType CHAR(10) NOT NULL,

    CONSTRAINT Chk_Staff_StaffType
        CHECK (StaffType in ('Vet', 'Technician')),

    CONSTRAINT Fk_Staff_Clinic
        FOREIGN KEY (ClinicID)
        REFERENCES PawsWell.Clinic (ClinicID)
);

CREATE TABLE PawsWell.Visit (
    VisitID INT NOT NULL PRIMARY KEY,
    PetID INT NOT NULL,
    VetID INT NOT NULL,
    ClinicID INT NOT NULL,
    InvoiceNumber INT NOT NULL UNIQUE,
    VisitDate DATE NOT NULL,
    VisitType CHAR(16) NOT NULL,
    PetWeightPounds TINYINT NOT NULL,
    AmountPaid DECIMAL(7,2) NOT NULL,
    PaymentMethod CHAR(6),

    CONSTRAINT Chk_Visit_PaymentMethod
        CHECK (PaymentMethod in ('Cash', 'Credit', 'Check')),

    CONSTRAINT Chk_Visit_AmountPaid
        CHECK (AmountPaid >= 0),

    CONSTRAINT Chk_Visit_VisitType
        CHECK (VisitType IN ('Initial Visit', 'Wellness', 'Sick', 'Emergency', 'Surgery', 'Dental', 'End of Life Care')),

    CONSTRAINT Fk_Visit_Pet
        FOREIGN KEY (PetID)
        REFERENCES PawsWell.Pet (PetID),

    CONSTRAINT Fk_Visit_Staff_Vet
        FOREIGN KEY (VetID)
        REFERENCES PawsWell.Staff (StaffID),

    CONSTRAINT Fk_Visit_Clinic
        FOREIGN KEY (ClinicID)
        REFERENCES PawsWell.Clinic (ClinicID)
);

CREATE TABLE PawsWell.VisitTechnician (
    VisitID INT NOT NULL,
    StaffID INT NOT NULL,

    PRIMARY KEY (VisitID, StaffID),

    CONSTRAINT Fk_VisitTechnician_Visit
        FOREIGN KEY (VisitID)
        REFERENCES PawsWell.Visit (VisitID),

    CONSTRAINT Fk_VisitTechnician_Staff
        FOREIGN KEY (StaffID)
        REFERENCES PawsWell.Staff (StaffID)
);

CREATE TABLE PawsWell.VisitService (
    VisitID INT NOT NULL,
    ServiceID INT NOT NULL,
    Quantity TINYINT NOT NULL,
    PriceCharged DECIMAL(7,2) NOT NULL,

    PRIMARY KEY (VisitID, ServiceID),

    CONSTRAINT Chk_VisitService_Quantity
        CHECK (Quantity > 0),

    CONSTRAINT Fk_VisitService_Visit
        FOREIGN KEY (VisitID)
        REFERENCES PawsWell.Visit (VisitID),

    CONSTRAINT Fk_VisitService_Service
        FOREIGN KEY (ServiceID)
        REFERENCES PawsWell.Service (ServiceID)
);

CREATE TABLE PawsWell.Prescription (
    VisitID INT NOT NULL,
    MedicationID INT NOT NULL,
    DoseAmount SMALLINT NOT NULL,
    Quantity TINYINT NOT NULL,

    PRIMARY KEY (VisitID, MedicationID),

    CONSTRAINT Chk_Prescription_Quantity
        CHECK (Quantity > 0),

    CONSTRAINT Fk_Prescription_Visit
        FOREIGN KEY (VisitID)
        REFERENCES PawsWell.Visit (VisitID),

    CONSTRAINT Fk_Prescription_Medication
        FOREIGN KEY (MedicationID)
        REFERENCES PawsWell.Medication (MedicationID)
);
