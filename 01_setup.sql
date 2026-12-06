-- Test database only. Does not reset existing data.
USE master;
GO
IF DB_ID(N'Portfolio_REST_Sync') IS NULL CREATE DATABASE Portfolio_REST_Sync;
GO
USE Portfolio_REST_Sync;
GO
IF OBJECT_ID(N'dbo.Products',N'U') IS NULL
CREATE TABLE dbo.Products (
 ProductID int NOT NULL PRIMARY KEY,
 SKU nvarchar(40) NOT NULL,
 ProductName nvarchar(200) NOT NULL,
 Price decimal(12,2) NOT NULL CHECK (Price>=0),
 IsActive bit NOT NULL,
 UpdatedAt datetime2(0) NOT NULL,
 Revision bigint NOT NULL CHECK (Revision>0)
);
IF OBJECT_ID(N'dbo.SyncState',N'U') IS NULL
CREATE TABLE dbo.SyncState (Feed varchar(40) PRIMARY KEY, Revision bigint NOT NULL, LastSuccessAt datetime2 NULL);
IF NOT EXISTS (SELECT 1 FROM dbo.SyncState WHERE Feed='products')
INSERT dbo.SyncState (Feed,Revision) VALUES ('products',0);
GO
