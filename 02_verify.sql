USE Portfolio_REST_Sync;
GO
SELECT COUNT(*) AS TotalProducts, SUM(CASE WHEN IsActive=0 THEN 1 ELSE 0 END) AS InactiveProducts, MAX(Revision) AS LatestProductRevision FROM dbo.Products;
SELECT Feed, Revision AS [Checkpoint], LastSuccessAt FROM dbo.SyncState;
SELECT COUNT(*) AS UpdatedProducts FROM dbo.Products WHERE ProductID<=100 AND Price=123.45;

SELECT ProductID, COUNT(*) AS Duplicates FROM dbo.Products GROUP BY ProductID HAVING COUNT(*) > 1;
