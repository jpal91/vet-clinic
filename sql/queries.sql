-- 1
-- SELECT * from each table, ordered by its PK. Only the first rows are shown;
-- COUNT(*) OVER () adds the table's total row count to every row. The window
-- is computed before LIMIT, so TotalRows is the full count.
SELECT *, COUNT(*) OVER () AS TotalRows
FROM PawsWell.Owner
ORDER BY OwnerID
LIMIT 5;

SELECT *, COUNT(*) OVER () AS TotalRows
FROM PawsWell.Clinic
ORDER BY ClinicID
LIMIT 5;

SELECT *, COUNT(*) OVER () AS TotalRows
FROM PawsWell.Service
ORDER BY ServiceID
LIMIT 5;

SELECT *, COUNT(*) OVER () AS TotalRows
FROM PawsWell.Medication
ORDER BY MedicationID
LIMIT 5;

SELECT *, COUNT(*) OVER () AS TotalRows
FROM PawsWell.Pet
ORDER BY PetID
LIMIT 5;

SELECT *, COUNT(*) OVER () AS TotalRows
FROM PawsWell.Staff
ORDER BY StaffID
LIMIT 5;

SELECT *, COUNT(*) OVER () AS TotalRows
FROM PawsWell.Visit
ORDER BY VisitID
LIMIT 5;

SELECT *, COUNT(*) OVER () AS TotalRows
FROM PawsWell.VisitTechnician
ORDER BY VisitID, StaffID
LIMIT 5;

SELECT *, COUNT(*) OVER () AS TotalRows
FROM PawsWell.VisitService
ORDER BY VisitID, ServiceID
LIMIT 5;

SELECT *, COUNT(*) OVER () AS TotalRows
FROM PawsWell.Prescription
ORDER BY VisitID, MedicationID
LIMIT 5;

-- 2
SELECT
    C.InvoiceNumber,
    A.ServiceID,
    A.ServiceName,
    A.ServiceType,
    B.Quantity,
    B.PriceCharged
FROM PawsWell.Service AS A
INNER JOIN PawsWell.VisitService AS B
    ON A.ServiceID = B.ServiceID
INNER JOIN PawsWell.Visit AS C
    ON B.VisitID = C.VisitID
WHERE C.InvoiceNumber = 41406
ORDER BY A.ServiceID;

-- 3
-- Every service appears, even one never billed (TimesBilled = 0).
-- With an INNER JOIN, unbilled services would drop out of the result.
SELECT
    A.ServiceID,
    A.ServiceName,
    COUNT(B.VisitID) AS TimesBilled
FROM PawsWell.Service AS A
LEFT JOIN PawsWell.VisitService AS B
    ON A.ServiceID = B.ServiceID
GROUP BY A.ServiceID, A.ServiceName
ORDER BY A.ServiceID;

-- 4
SELECT
    A.InvoiceNumber,
    SUM(B.Quantity * B.PriceCharged) AS Total,
    COUNT(*) AS ServiceLines,
    COUNT(*) OVER () AS TotalRows
FROM PawsWell.Visit AS A
INNER JOIN PawsWell.VisitService AS B
    ON A.VisitID = B.VisitID
GROUP BY A.VisitID
HAVING Total > (
    SELECT AVG(Sub.VisitTotal)
    FROM (
        SELECT SUM(Quantity * PriceCharged) AS VisitTotal
        FROM PawsWell.VisitService
        GROUP BY VisitID
    ) AS Sub
)
ORDER BY A.InvoiceNumber
LIMIT 5;

-- 5
SELECT
    VisitID,
    InvoiceNumber AS VisitWithVaccine,
    VisitDate,
    COUNT(*) OVER () AS TotalRows
FROM PawsWell.Visit
WHERE VisitID IN (
    SELECT VisitID
    FROM PawsWell.VisitService
    WHERE ServiceID IN (
        SELECT ServiceID
        FROM PawsWell.Service
        WHERE ServiceType = 'Vaccine'
    )
)
ORDER BY VisitID
LIMIT 5;

-- 6
SELECT
    B.ClinicName,
    A.VisitType,
    COUNT(*) AS TotalCustomerVisits,
    SUM(A.AmountPaid) AS RevenueCollected
FROM PawsWell.Visit AS A
INNER JOIN PawsWell.Clinic AS B
    ON A.ClinicID = B.ClinicID
GROUP BY B.ClinicName, A.VisitType
ORDER BY B.ClinicName, A.VisitType;

-- 7
SELECT
    PetID,
    PetName AS PetsWithNoEmergencyVisits,
    COUNT(*) OVER () AS TotalRows
FROM PawsWell.Pet
WHERE PetID NOT IN (
    SELECT PetID FROM PawsWell.Visit
    WHERE VisitType = 'Emergency'
)
ORDER BY PetID
LIMIT 10;

-- 8
SELECT
    V.InvoiceNumber,
    V.Total AS TotalInvoiced,
    V.AmountPaid,
    CASE
        WHEN V.AmountPaid >= V.Total THEN 'Paid'
        WHEN V.AmountPaid < V.Total AND V.AmountPaid > 0 THEN 'Partial'
        ELSE 'Unpaid'
    END AS PaymentStatus,
    COUNT(*) OVER () AS TotalRows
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
ORDER BY V.InvoiceNumber
LIMIT 10;

-- 8 (summary): how many visits fall into each CASE label
SELECT
    S.PaymentStatus,
    COUNT(*) AS Visits,
    SUM(S.Total) AS TotalInvoiced,
    SUM(S.AmountPaid) AS TotalPaid,
    SUM(S.Total - S.AmountPaid) AS BalanceDue
FROM (
    SELECT
        V.Total,
        V.AmountPaid,
        CASE
            WHEN V.AmountPaid >= V.Total THEN 'Paid'
            WHEN V.AmountPaid < V.Total AND V.AmountPaid > 0 THEN 'Partial'
            ELSE 'Unpaid'
        END AS PaymentStatus
    FROM (
        SELECT
            A.VisitID,
            A.AmountPaid,
            SUM(B.Quantity * B.PriceCharged) AS Total
        FROM PawsWell.Visit AS A
        LEFT JOIN PawsWell.VisitService AS B
            ON A.VisitID = B.VisitID
        GROUP BY A.VisitID
    ) AS V
) AS S
GROUP BY S.PaymentStatus
ORDER BY S.PaymentStatus;

-- 9
SELECT
    A.PetID,
    A.PetName AS PetNameWithoutWellnessVisit,
    COUNT(*) OVER () AS TotalRows
FROM PawsWell.Pet AS A
WHERE NOT EXISTS (
    SELECT PetID
    FROM PawsWell.Visit
    WHERE VisitType = 'Wellness' AND PetID = A.PetID
)
ORDER BY A.PetID
LIMIT 10;

-- 10
SELECT
    A.OwnerID,
    A.FirstName AS OwnerFirstName,
    A.LastName AS OwnerLastName,
    COUNT(B.PetID) AS InsuredPetCount,
    COUNT(*) OVER () AS TotalRows
FROM PawsWell.Owner AS A
INNER JOIN (
    SELECT OwnerID, PetID FROM PawsWell.Pet
    WHERE InsuranceProvider IS NOT NULL
) AS B
    ON A.OwnerID = B.OwnerID
GROUP BY A.OwnerID
ORDER BY A.OwnerID
LIMIT 10;
