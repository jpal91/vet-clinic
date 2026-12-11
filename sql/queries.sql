SELECT *, COUNT(*) as count
FROM PawsWell.Owner
ORDER BY OwnerID
LIMIT 5;

SELECT *, COUNT(*) as count
FROM PawsWell.Clinic
ORDER BY ClinicID
LIMIT 5;

SELECT *, COUNT(*) as count
FROM PawsWell.Service
ORDER BY ServiceID
LIMIT 5;

SELECT *, COUNT(*) as count
FROM PawsWell.Medication
ORDER BY MedicationID
LIMIT 5;

SELECT *, COUNT(*) as count
FROM PawsWell.Pet
ORDER BY PetID
LIMIT 5;

SELECT *, COUNT(*) as count
FROM PawsWell.Staff
ORDER BY StaffID
LIMIT 5;

SELECT *, COUNT(*) as count
FROM PawsWell.Visit
ORDER BY VisitID
LIMIT 5;

SELECT *, COUNT(*) as count
FROM PawsWell.VisitTechnician
ORDER BY (VisitID, StaffID)
LIMIT 5;

SELECT *, COUNT(*) as count
FROM PawsWell.VisitService
ORDER BY (VisitID, ServiceID)
LIMIT 5;

SELECT *, COUNT(*) as count
FROM PawsWell.Prescription
ORDER BY (VisitID, MedicationID)
LIMIT 5;

-- 2
SELECT
    C.InvoiceNumber,
    A.ServiceName,
    A.ServiceType,
    B.Quantity,
    B.PriceCharged
FROM PawsWell.Service AS A
INNER JOIN PawsWell.VisitService AS B
    ON A.ServiceID = B.ServiceID
INNER JOIN PawsWell.Visit AS C
    ON B.VisitID = C.VisitID
WHERE C.InvoiceNumber = '41406';

-- 3
SELECT
    A.ServiceID,
    A.ServiceName,
    B.VisitID
FROM PawsWell.Service AS A
LEFT JOIN PawsWell.VisitService AS B
    ON A.ServiceID = B.ServiceID
WHERE B.VisitID IS NULL;

-- 4
SELECT
    A.InvoiceNumber,
    SUM(B.Quantity * B.PriceCharged) as Total,
    COUNT(*) AS RowCount
FROM PawsWell.Visit AS A
INNER JOIN PawsWell.VisitService AS B
    ON A.VisitID = B.VisitID
GROUP BY A.VisitID
HAVING Total > (
    SELECT AVG(Sub.VisitedTotal)
    FROM (
        SELECT SUM(Quantity * PriceCharged) AS VisitedTotal
        FROM PawsWell.VisitService
        GROUP BY VisitID
    ) AS Sub
)
LIMIT 5;

-- 5
SELECT
    InvoiceNumber AS VisitWithVaccine
FROM PawsWell.Visit AS A
INNER JOIN PawsWell.VisitService AS B
    ON A.VisitID = B.VisitID
WHERE B.ServiceID IN (
    SELECT ServiceID
    FROM PawsWell.Service
    WHERE ServiceType = 'Vaccine'
)
LIMIT 5;

-- 6
SELECT
    B.ClinicName,
    A.VisitType,
    COUNT(*) AS TotalCustomerVisits,
    SUM(A.AmountPaid) AS RevenueFromType
FROM PawsWell.Visit AS A
INNER JOIN PawsWell.Clinic AS B
    ON A.ClinicID = B.ClinicID
GROUP BY B.ClinicName, A.VisitType
LIMIT 5;

-- 7
SELECT DISTINCT(PetName) AS PetsWithNoEmergencyVisits
FROM PawsWell.Pet
WHERE PetID NOT IN (
    SELECT PetID FROM PawsWell.Visit
    WHERE VisitType = 'Emergency'
);

-- 8
SELECT
    V.InvoiceNumber,
    V.Total AS TotalInvoiced,
    V.AmountPaid,
    CASE
        WHEN V.AmountPaid >= V.total THEN 'Paid'
        WHEN V.AmountPaid < V.total AND V.AmountPaid > 0 THEN 'Partial'
        ELSE 'Unpaid'
    END AS PaymentStatus
FROM (
    SELECT
        A.VisitID,
        A.InvoiceNumber,
        A.AmountPaid,
        SUM(B.Quantity * B.PriceCharged) AS Total
    FROM PawsWell.Visit AS A
    LEFT JOIN PawsWell.VisitService AS B
        ON A.VisitID = B.VisitID
    GROUP BY A.VisitID
) AS V
LIMIT 10;

-- 9
SELECT A.PetName AS PetNameWithoutWellnessVisit
FROM PawsWell.Pet AS A
WHERE NOT EXISTS (
    SELECT PetID
    FROM PawsWell.Visit
    WHERE VisitType = 'Wellness' AND PetID = A.PetID
);

-- 10
-- SELECT A.FirstName, A.LastName
-- FROM PawsWell.Owner AS A
-- WHERE A.OwnerID IN (
--     SELECT OwnerID FROM PawsWell.Pet
--     WHERE InsuranceProvider IS NOT NULL
-- );

SELECT
    A.FirstName AS OwnerFirstName,
    A.LastName AS OwnerLastName,
    COUNT(B.PetID) AS InsuredPetCount
FROM PawsWell.Owner AS A
INNER JOIN (
    SELECT OwnerID, PetID FROM PawsWell.Pet
    WHERE InsuranceProvider IS NOT NULL
) AS B
    ON A.OwnerID = B.OwnerID
GROUP BY A.OwnerID;
