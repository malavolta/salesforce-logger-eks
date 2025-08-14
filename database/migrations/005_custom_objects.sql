-- PostgreSQL DDL for Salesforce Custom Objects
-- Generated automatically from Salesforce org metadata
-- 
-- This script creates tables for all custom objects that contain data
--
-- Usage:
--   psql -h localhost -U postgres -d salesforce_logs -f custom_objects_schema.sql
--

-- Create schema if it doesn't exist
CREATE SCHEMA IF NOT EXISTS custom_objects;

-- Set search path
SET search_path TO custom_objects, public;

-- Table for Salesforce custom object: ActiveProfileMetric (Active Profile Metric)
-- Records in Salesforce: 1,938
CREATE TABLE IF NOT EXISTS activeprofilemetric (
    -- PostgreSQL primary key
    pg_id BIGSERIAL PRIMARY KEY,
    
    -- Salesforce fields
    id VARCHAR(18),
    metricsdate DATE NOT NULL,
    userlicenseid VARCHAR(18) NOT NULL,
    profileid VARCHAR(18),
    systemmodstamp TIMESTAMP WITH TIME ZONE NOT NULL,
    assignedusercount INTEGER,
    activeusercount INTEGER,
    
    -- Processing metadata
    sf_extracted_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    sf_processing_run_id UUID,
    sf_last_modified TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for activeprofilemetric
CREATE INDEX IF NOT EXISTS idx_activeprofilemetric_id ON activeprofilemetric (id);
CREATE INDEX IF NOT EXISTS idx_activeprofilemetric_extracted ON activeprofilemetric (sf_extracted_at);
CREATE INDEX IF NOT EXISTS idx_activeprofilemetric_run_id ON activeprofilemetric (sf_processing_run_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_activeprofilemetric_sf_unique ON activeprofilemetric (id, sf_processing_run_id);

COMMENT ON TABLE activeprofilemetric IS 'Data from Salesforce custom object ActiveProfileMetric (Active Profile Metric)';
COMMENT ON COLUMN activeprofilemetric.pg_id IS 'PostgreSQL primary key';
COMMENT ON COLUMN activeprofilemetric.id IS 'Salesforce record ID';
COMMENT ON COLUMN activeprofilemetric.sf_extracted_at IS 'Timestamp when record was extracted from Salesforce';
COMMENT ON COLUMN activeprofilemetric.sf_processing_run_id IS 'UUID of the extraction run';

-- Table for Salesforce custom object: ActiveFeatureLicenseMetric (Active Feature License Metric)
-- Records in Salesforce: 741
CREATE TABLE IF NOT EXISTS activefeaturelicensemetric (
    -- PostgreSQL primary key
    pg_id BIGSERIAL PRIMARY KEY,
    
    -- Salesforce fields
    id VARCHAR(18),
    metricsdate DATE NOT NULL,
    featuretype VARCHAR(255) NOT NULL,
    systemmodstamp TIMESTAMP WITH TIME ZONE NOT NULL,
    assignedusercount INTEGER,
    activeusercount INTEGER,
    totallicensecount INTEGER,
    
    -- Processing metadata
    sf_extracted_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    sf_processing_run_id UUID,
    sf_last_modified TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for activefeaturelicensemetric
CREATE INDEX IF NOT EXISTS idx_activefeaturelicensemetric_id ON activefeaturelicensemetric (id);
CREATE INDEX IF NOT EXISTS idx_activefeaturelicensemetric_extracted ON activefeaturelicensemetric (sf_extracted_at);
CREATE INDEX IF NOT EXISTS idx_activefeaturelicensemetric_run_id ON activefeaturelicensemetric (sf_processing_run_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_activefeaturelicensemetric_sf_unique ON activefeaturelicensemetric (id, sf_processing_run_id);

COMMENT ON TABLE activefeaturelicensemetric IS 'Data from Salesforce custom object ActiveFeatureLicenseMetric (Active Feature License Metric)';
COMMENT ON COLUMN activefeaturelicensemetric.pg_id IS 'PostgreSQL primary key';
COMMENT ON COLUMN activefeaturelicensemetric.id IS 'Salesforce record ID';
COMMENT ON COLUMN activefeaturelicensemetric.sf_extracted_at IS 'Timestamp when record was extracted from Salesforce';
COMMENT ON COLUMN activefeaturelicensemetric.sf_processing_run_id IS 'UUID of the extraction run';

-- Table for Salesforce custom object: ActivePermSetLicenseMetric (Active Permission Set License Metric)
-- Records in Salesforce: 171
CREATE TABLE IF NOT EXISTS activepermsetlicensemetric (
    -- PostgreSQL primary key
    pg_id BIGSERIAL PRIMARY KEY,
    
    -- Salesforce fields
    id VARCHAR(18),
    metricsdate DATE NOT NULL,
    permissionsetlicenseid VARCHAR(18) NOT NULL,
    systemmodstamp TIMESTAMP WITH TIME ZONE NOT NULL,
    assignedusercount INTEGER,
    activeusercount INTEGER,
    developername VARCHAR(255),
    masterlabel VARCHAR(255),
    totallicenses INTEGER,
    
    -- Processing metadata
    sf_extracted_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    sf_processing_run_id UUID,
    sf_last_modified TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for activepermsetlicensemetric
CREATE INDEX IF NOT EXISTS idx_activepermsetlicensemetric_id ON activepermsetlicensemetric (id);
CREATE INDEX IF NOT EXISTS idx_activepermsetlicensemetric_extracted ON activepermsetlicensemetric (sf_extracted_at);
CREATE INDEX IF NOT EXISTS idx_activepermsetlicensemetric_run_id ON activepermsetlicensemetric (sf_processing_run_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_activepermsetlicensemetric_sf_unique ON activepermsetlicensemetric (id, sf_processing_run_id);

COMMENT ON TABLE activepermsetlicensemetric IS 'Data from Salesforce custom object ActivePermSetLicenseMetric (Active Permission Set License Metric)';
COMMENT ON COLUMN activepermsetlicensemetric.pg_id IS 'PostgreSQL primary key';
COMMENT ON COLUMN activepermsetlicensemetric.id IS 'Salesforce record ID';
COMMENT ON COLUMN activepermsetlicensemetric.sf_extracted_at IS 'Timestamp when record was extracted from Salesforce';
COMMENT ON COLUMN activepermsetlicensemetric.sf_processing_run_id IS 'UUID of the extraction run';

-- Table for Salesforce custom object: Armament__c (Armament)
-- Records in Salesforce: 122
CREATE TABLE IF NOT EXISTS armament (
    -- PostgreSQL primary key
    pg_id BIGSERIAL PRIMARY KEY,
    
    -- Salesforce fields
    id VARCHAR(18),
    isdeleted BOOLEAN NOT NULL,
    name VARCHAR(255),
    createddate TIMESTAMP WITH TIME ZONE NOT NULL,
    createdbyid VARCHAR(18) NOT NULL,
    lastmodifieddate TIMESTAMP WITH TIME ZONE NOT NULL,
    lastmodifiedbyid VARCHAR(18) NOT NULL,
    systemmodstamp TIMESTAMP WITH TIME ZONE NOT NULL,
    lastvieweddate TIMESTAMP WITH TIME ZONE,
    lastreferenceddate TIMESTAMP WITH TIME ZONE,
    storage_location__c VARCHAR(18) NOT NULL,
    quantity__c NUMERIC(18,2) NOT NULL,
    type__c VARCHAR(18),
    
    -- Processing metadata
    sf_extracted_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    sf_processing_run_id UUID,
    sf_last_modified TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for armament
CREATE INDEX IF NOT EXISTS idx_armament_id ON armament (id);
CREATE INDEX IF NOT EXISTS idx_armament_extracted ON armament (sf_extracted_at);
CREATE INDEX IF NOT EXISTS idx_armament_run_id ON armament (sf_processing_run_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_armament_sf_unique ON armament (id, sf_processing_run_id);

COMMENT ON TABLE armament IS 'Data from Salesforce custom object Armament__c (Armament)';
COMMENT ON COLUMN armament.pg_id IS 'PostgreSQL primary key';
COMMENT ON COLUMN armament.id IS 'Salesforce record ID';
COMMENT ON COLUMN armament.sf_extracted_at IS 'Timestamp when record was extracted from Salesforce';
COMMENT ON COLUMN armament.sf_processing_run_id IS 'UUID of the extraction run';

-- Table for Salesforce custom object: Personnel__c (Personnel)
-- Records in Salesforce: 94
CREATE TABLE IF NOT EXISTS personnel (
    -- PostgreSQL primary key
    pg_id BIGSERIAL PRIMARY KEY,
    
    -- Salesforce fields
    id VARCHAR(18),
    isdeleted BOOLEAN NOT NULL,
    name VARCHAR(255),
    createddate TIMESTAMP WITH TIME ZONE NOT NULL,
    createdbyid VARCHAR(18) NOT NULL,
    lastmodifieddate TIMESTAMP WITH TIME ZONE NOT NULL,
    lastmodifiedbyid VARCHAR(18) NOT NULL,
    systemmodstamp TIMESTAMP WITH TIME ZONE NOT NULL,
    lastvieweddate TIMESTAMP WITH TIME ZONE,
    lastreferenceddate TIMESTAMP WITH TIME ZONE,
    castle__c VARCHAR(18) NOT NULL,
    quarters__c VARCHAR(18),
    assignment__c VARCHAR(18),
    role__c VARCHAR(255),
    title__c VARCHAR(255),
    type__c VARCHAR(18),
    performance_rating__c NUMERIC(18,2),
    favorite_color__c VARCHAR(255),
    favorite_animal__c VARCHAR(255),
    age__c NUMERIC(18,2),
    terminated__c BOOLEAN NOT NULL,
    disloyal_subject__c BOOLEAN NOT NULL,
    
    -- Processing metadata
    sf_extracted_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    sf_processing_run_id UUID,
    sf_last_modified TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for personnel
CREATE INDEX IF NOT EXISTS idx_personnel_id ON personnel (id);
CREATE INDEX IF NOT EXISTS idx_personnel_extracted ON personnel (sf_extracted_at);
CREATE INDEX IF NOT EXISTS idx_personnel_run_id ON personnel (sf_processing_run_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_personnel_sf_unique ON personnel (id, sf_processing_run_id);

COMMENT ON TABLE personnel IS 'Data from Salesforce custom object Personnel__c (Personnel)';
COMMENT ON COLUMN personnel.pg_id IS 'PostgreSQL primary key';
COMMENT ON COLUMN personnel.id IS 'Salesforce record ID';
COMMENT ON COLUMN personnel.sf_extracted_at IS 'Timestamp when record was extracted from Salesforce';
COMMENT ON COLUMN personnel.sf_processing_run_id IS 'UUID of the extraction run';

-- Table for Salesforce custom object: Property__c (Property)
-- Records in Salesforce: 64
CREATE TABLE IF NOT EXISTS property (
    -- PostgreSQL primary key
    pg_id BIGSERIAL PRIMARY KEY,
    
    -- Salesforce fields
    id VARCHAR(18),
    isdeleted BOOLEAN NOT NULL,
    name VARCHAR(255),
    recordtypeid VARCHAR(18),
    createddate TIMESTAMP WITH TIME ZONE NOT NULL,
    createdbyid VARCHAR(18) NOT NULL,
    lastmodifieddate TIMESTAMP WITH TIME ZONE NOT NULL,
    lastmodifiedbyid VARCHAR(18) NOT NULL,
    systemmodstamp TIMESTAMP WITH TIME ZONE NOT NULL,
    lastvieweddate TIMESTAMP WITH TIME ZONE,
    lastreferenceddate TIMESTAMP WITH TIME ZONE,
    castle__c VARCHAR(18) NOT NULL,
    type__c VARCHAR(255),
    parent__c VARCHAR(18),
    notes__c VARCHAR(255),
    
    -- Processing metadata
    sf_extracted_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    sf_processing_run_id UUID,
    sf_last_modified TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for property
CREATE INDEX IF NOT EXISTS idx_property_id ON property (id);
CREATE INDEX IF NOT EXISTS idx_property_extracted ON property (sf_extracted_at);
CREATE INDEX IF NOT EXISTS idx_property_run_id ON property (sf_processing_run_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_property_sf_unique ON property (id, sf_processing_run_id);

COMMENT ON TABLE property IS 'Data from Salesforce custom object Property__c (Property)';
COMMENT ON COLUMN property.pg_id IS 'PostgreSQL primary key';
COMMENT ON COLUMN property.id IS 'Salesforce record ID';
COMMENT ON COLUMN property.sf_extracted_at IS 'Timestamp when record was extracted from Salesforce';
COMMENT ON COLUMN property.sf_processing_run_id IS 'UUID of the extraction run';

-- Table for Salesforce custom object: Resource_Type__c (Resource Type)
-- Records in Salesforce: 40
CREATE TABLE IF NOT EXISTS resource_type (
    -- PostgreSQL primary key
    pg_id BIGSERIAL PRIMARY KEY,
    
    -- Salesforce fields
    id VARCHAR(18),
    ownerid VARCHAR(18) NOT NULL,
    isdeleted BOOLEAN NOT NULL,
    name VARCHAR(255),
    recordtypeid VARCHAR(18),
    createddate TIMESTAMP WITH TIME ZONE NOT NULL,
    createdbyid VARCHAR(18) NOT NULL,
    lastmodifieddate TIMESTAMP WITH TIME ZONE NOT NULL,
    lastmodifiedbyid VARCHAR(18) NOT NULL,
    systemmodstamp TIMESTAMP WITH TIME ZONE NOT NULL,
    lastactivitydate DATE,
    lastvieweddate TIMESTAMP WITH TIME ZONE,
    lastreferenceddate TIMESTAMP WITH TIME ZONE,
    
    -- Processing metadata
    sf_extracted_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    sf_processing_run_id UUID,
    sf_last_modified TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for resource_type
CREATE INDEX IF NOT EXISTS idx_resource_type_id ON resource_type (id);
CREATE INDEX IF NOT EXISTS idx_resource_type_extracted ON resource_type (sf_extracted_at);
CREATE INDEX IF NOT EXISTS idx_resource_type_run_id ON resource_type (sf_processing_run_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_resource_type_sf_unique ON resource_type (id, sf_processing_run_id);

COMMENT ON TABLE resource_type IS 'Data from Salesforce custom object Resource_Type__c (Resource Type)';
COMMENT ON COLUMN resource_type.pg_id IS 'PostgreSQL primary key';
COMMENT ON COLUMN resource_type.id IS 'Salesforce record ID';
COMMENT ON COLUMN resource_type.sf_extracted_at IS 'Timestamp when record was extracted from Salesforce';
COMMENT ON COLUMN resource_type.sf_processing_run_id IS 'UUID of the extraction run';

-- Table for Salesforce custom object: Supply__c (Supply)
-- Records in Salesforce: 35
CREATE TABLE IF NOT EXISTS supply (
    -- PostgreSQL primary key
    pg_id BIGSERIAL PRIMARY KEY,
    
    -- Salesforce fields
    id VARCHAR(18),
    isdeleted BOOLEAN NOT NULL,
    name VARCHAR(255),
    createddate TIMESTAMP WITH TIME ZONE NOT NULL,
    createdbyid VARCHAR(18) NOT NULL,
    lastmodifieddate TIMESTAMP WITH TIME ZONE NOT NULL,
    lastmodifiedbyid VARCHAR(18) NOT NULL,
    systemmodstamp TIMESTAMP WITH TIME ZONE NOT NULL,
    lastvieweddate TIMESTAMP WITH TIME ZONE,
    lastreferenceddate TIMESTAMP WITH TIME ZONE,
    storage_location__c VARCHAR(18) NOT NULL,
    quantity__c NUMERIC(18,2) NOT NULL,
    type__c VARCHAR(18),
    nobles_only__c BOOLEAN NOT NULL,
    
    -- Processing metadata
    sf_extracted_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    sf_processing_run_id UUID,
    sf_last_modified TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for supply
CREATE INDEX IF NOT EXISTS idx_supply_id ON supply (id);
CREATE INDEX IF NOT EXISTS idx_supply_extracted ON supply (sf_extracted_at);
CREATE INDEX IF NOT EXISTS idx_supply_run_id ON supply (sf_processing_run_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_supply_sf_unique ON supply (id, sf_processing_run_id);

COMMENT ON TABLE supply IS 'Data from Salesforce custom object Supply__c (Supply)';
COMMENT ON COLUMN supply.pg_id IS 'PostgreSQL primary key';
COMMENT ON COLUMN supply.id IS 'Salesforce record ID';
COMMENT ON COLUMN supply.sf_extracted_at IS 'Timestamp when record was extracted from Salesforce';
COMMENT ON COLUMN supply.sf_processing_run_id IS 'UUID of the extraction run';

-- Table for Salesforce custom object: Treasures__c (Treasure)
-- Records in Salesforce: 32
CREATE TABLE IF NOT EXISTS treasures (
    -- PostgreSQL primary key
    pg_id BIGSERIAL PRIMARY KEY,
    
    -- Salesforce fields
    id VARCHAR(18),
    ownerid VARCHAR(18) NOT NULL,
    isdeleted BOOLEAN NOT NULL,
    name VARCHAR(255),
    createddate TIMESTAMP WITH TIME ZONE NOT NULL,
    createdbyid VARCHAR(18) NOT NULL,
    lastmodifieddate TIMESTAMP WITH TIME ZONE NOT NULL,
    lastmodifiedbyid VARCHAR(18) NOT NULL,
    systemmodstamp TIMESTAMP WITH TIME ZONE NOT NULL,
    lastvieweddate TIMESTAMP WITH TIME ZONE,
    lastreferenceddate TIMESTAMP WITH TIME ZONE,
    location__c TEXT,
    description__c TEXT,
    found__c BOOLEAN NOT NULL,
    type__c VARCHAR(255),
    castle__c VARCHAR(18),
    storage_location__c VARCHAR(18),
    
    -- Processing metadata
    sf_extracted_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    sf_processing_run_id UUID,
    sf_last_modified TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for treasures
CREATE INDEX IF NOT EXISTS idx_treasures_id ON treasures (id);
CREATE INDEX IF NOT EXISTS idx_treasures_extracted ON treasures (sf_extracted_at);
CREATE INDEX IF NOT EXISTS idx_treasures_run_id ON treasures (sf_processing_run_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_treasures_sf_unique ON treasures (id, sf_processing_run_id);

COMMENT ON TABLE treasures IS 'Data from Salesforce custom object Treasures__c (Treasure)';
COMMENT ON COLUMN treasures.pg_id IS 'PostgreSQL primary key';
COMMENT ON COLUMN treasures.id IS 'Salesforce record ID';
COMMENT ON COLUMN treasures.sf_extracted_at IS 'Timestamp when record was extracted from Salesforce';
COMMENT ON COLUMN treasures.sf_processing_run_id IS 'UUID of the extraction run';

-- Table for Salesforce custom object: Coin_Purse__c (Coin Purse)
-- Records in Salesforce: 15
CREATE TABLE IF NOT EXISTS coin_purse (
    -- PostgreSQL primary key
    pg_id BIGSERIAL PRIMARY KEY,
    
    -- Salesforce fields
    id VARCHAR(18),
    ownerid VARCHAR(18) NOT NULL,
    isdeleted BOOLEAN NOT NULL,
    name VARCHAR(255) NOT NULL,
    createddate TIMESTAMP WITH TIME ZONE NOT NULL,
    createdbyid VARCHAR(18) NOT NULL,
    lastmodifieddate TIMESTAMP WITH TIME ZONE NOT NULL,
    lastmodifiedbyid VARCHAR(18) NOT NULL,
    systemmodstamp TIMESTAMP WITH TIME ZONE NOT NULL,
    lastvieweddate TIMESTAMP WITH TIME ZONE,
    lastreferenceddate TIMESTAMP WITH TIME ZONE,
    gold_coins__c NUMERIC(18,2),
    silver_coins__c NUMERIC(18,2),
    copper_coins__c NUMERIC(18,2),
    coin_purse_owner__c VARCHAR(18),
    coin_location__c TEXT,
    
    -- Processing metadata
    sf_extracted_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    sf_processing_run_id UUID,
    sf_last_modified TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for coin_purse
CREATE INDEX IF NOT EXISTS idx_coin_purse_id ON coin_purse (id);
CREATE INDEX IF NOT EXISTS idx_coin_purse_extracted ON coin_purse (sf_extracted_at);
CREATE INDEX IF NOT EXISTS idx_coin_purse_run_id ON coin_purse (sf_processing_run_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_coin_purse_sf_unique ON coin_purse (id, sf_processing_run_id);

COMMENT ON TABLE coin_purse IS 'Data from Salesforce custom object Coin_Purse__c (Coin Purse)';
COMMENT ON COLUMN coin_purse.pg_id IS 'PostgreSQL primary key';
COMMENT ON COLUMN coin_purse.id IS 'Salesforce record ID';
COMMENT ON COLUMN coin_purse.sf_extracted_at IS 'Timestamp when record was extracted from Salesforce';
COMMENT ON COLUMN coin_purse.sf_processing_run_id IS 'UUID of the extraction run';

-- Table for Salesforce custom object: Jouster__c (Jouster)
-- Records in Salesforce: 11
CREATE TABLE IF NOT EXISTS jouster (
    -- PostgreSQL primary key
    pg_id BIGSERIAL PRIMARY KEY,
    
    -- Salesforce fields
    id VARCHAR(18),
    ownerid VARCHAR(18) NOT NULL,
    isdeleted BOOLEAN NOT NULL,
    name VARCHAR(255) NOT NULL,
    createddate TIMESTAMP WITH TIME ZONE NOT NULL,
    createdbyid VARCHAR(18) NOT NULL,
    lastmodifieddate TIMESTAMP WITH TIME ZONE NOT NULL,
    lastmodifiedbyid VARCHAR(18) NOT NULL,
    systemmodstamp TIMESTAMP WITH TIME ZONE NOT NULL,
    lastvieweddate TIMESTAMP WITH TIME ZONE,
    lastreferenceddate TIMESTAMP WITH TIME ZONE,
    castle__c VARCHAR(18),
    score__c NUMERIC(18,2),
    color__c VARCHAR(255),
    rank__c NUMERIC(18,2),
    participant_name__c VARCHAR(18),
    
    -- Processing metadata
    sf_extracted_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    sf_processing_run_id UUID,
    sf_last_modified TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for jouster
CREATE INDEX IF NOT EXISTS idx_jouster_id ON jouster (id);
CREATE INDEX IF NOT EXISTS idx_jouster_extracted ON jouster (sf_extracted_at);
CREATE INDEX IF NOT EXISTS idx_jouster_run_id ON jouster (sf_processing_run_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_jouster_sf_unique ON jouster (id, sf_processing_run_id);

COMMENT ON TABLE jouster IS 'Data from Salesforce custom object Jouster__c (Jouster)';
COMMENT ON COLUMN jouster.pg_id IS 'PostgreSQL primary key';
COMMENT ON COLUMN jouster.id IS 'Salesforce record ID';
COMMENT ON COLUMN jouster.sf_extracted_at IS 'Timestamp when record was extracted from Salesforce';
COMMENT ON COLUMN jouster.sf_processing_run_id IS 'UUID of the extraction run';

-- Table for Salesforce custom object: API_Log__c (API Log)
-- Records in Salesforce: 10
CREATE TABLE IF NOT EXISTS api_log (
    -- PostgreSQL primary key
    pg_id BIGSERIAL PRIMARY KEY,
    
    -- Salesforce fields
    id VARCHAR(18),
    ownerid VARCHAR(18) NOT NULL,
    isdeleted BOOLEAN NOT NULL,
    name VARCHAR(255) NOT NULL,
    createddate TIMESTAMP WITH TIME ZONE NOT NULL,
    createdbyid VARCHAR(18) NOT NULL,
    lastmodifieddate TIMESTAMP WITH TIME ZONE NOT NULL,
    lastmodifiedbyid VARCHAR(18) NOT NULL,
    systemmodstamp TIMESTAMP WITH TIME ZONE NOT NULL,
    
    -- Processing metadata
    sf_extracted_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    sf_processing_run_id UUID,
    sf_last_modified TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for api_log
CREATE INDEX IF NOT EXISTS idx_api_log_id ON api_log (id);
CREATE INDEX IF NOT EXISTS idx_api_log_extracted ON api_log (sf_extracted_at);
CREATE INDEX IF NOT EXISTS idx_api_log_run_id ON api_log (sf_processing_run_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_api_log_sf_unique ON api_log (id, sf_processing_run_id);

COMMENT ON TABLE api_log IS 'Data from Salesforce custom object API_Log__c (API Log)';
COMMENT ON COLUMN api_log.pg_id IS 'PostgreSQL primary key';
COMMENT ON COLUMN api_log.id IS 'Salesforce record ID';
COMMENT ON COLUMN api_log.sf_extracted_at IS 'Timestamp when record was extracted from Salesforce';
COMMENT ON COLUMN api_log.sf_processing_run_id IS 'UUID of the extraction run';

-- Table for Salesforce custom object: EnCrypt_Decrypt__c (EnCrypt_Decrypt)
-- Records in Salesforce: 9
CREATE TABLE IF NOT EXISTS encrypt_decrypt (
    -- PostgreSQL primary key
    pg_id BIGSERIAL PRIMARY KEY,
    
    -- Salesforce fields
    id VARCHAR(18),
    ownerid VARCHAR(18) NOT NULL,
    isdeleted BOOLEAN NOT NULL,
    name VARCHAR(255),
    createddate TIMESTAMP WITH TIME ZONE NOT NULL,
    createdbyid VARCHAR(18) NOT NULL,
    lastmodifieddate TIMESTAMP WITH TIME ZONE NOT NULL,
    lastmodifiedbyid VARCHAR(18) NOT NULL,
    systemmodstamp TIMESTAMP WITH TIME ZONE NOT NULL,
    
    -- Processing metadata
    sf_extracted_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    sf_processing_run_id UUID,
    sf_last_modified TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for encrypt_decrypt
CREATE INDEX IF NOT EXISTS idx_encrypt_decrypt_id ON encrypt_decrypt (id);
CREATE INDEX IF NOT EXISTS idx_encrypt_decrypt_extracted ON encrypt_decrypt (sf_extracted_at);
CREATE INDEX IF NOT EXISTS idx_encrypt_decrypt_run_id ON encrypt_decrypt (sf_processing_run_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_encrypt_decrypt_sf_unique ON encrypt_decrypt (id, sf_processing_run_id);

COMMENT ON TABLE encrypt_decrypt IS 'Data from Salesforce custom object EnCrypt_Decrypt__c (EnCrypt_Decrypt)';
COMMENT ON COLUMN encrypt_decrypt.pg_id IS 'PostgreSQL primary key';
COMMENT ON COLUMN encrypt_decrypt.id IS 'Salesforce record ID';
COMMENT ON COLUMN encrypt_decrypt.sf_extracted_at IS 'Timestamp when record was extracted from Salesforce';
COMMENT ON COLUMN encrypt_decrypt.sf_processing_run_id IS 'UUID of the extraction run';

-- Table for Salesforce custom object: Creature__c (Creature)
-- Records in Salesforce: 7
CREATE TABLE IF NOT EXISTS creature (
    -- PostgreSQL primary key
    pg_id BIGSERIAL PRIMARY KEY,
    
    -- Salesforce fields
    id VARCHAR(18),
    ownerid VARCHAR(18) NOT NULL,
    isdeleted BOOLEAN NOT NULL,
    name VARCHAR(255),
    createddate TIMESTAMP WITH TIME ZONE NOT NULL,
    createdbyid VARCHAR(18) NOT NULL,
    lastmodifieddate TIMESTAMP WITH TIME ZONE NOT NULL,
    lastmodifiedbyid VARCHAR(18) NOT NULL,
    systemmodstamp TIMESTAMP WITH TIME ZONE NOT NULL,
    lastvieweddate TIMESTAMP WITH TIME ZONE,
    lastreferenceddate TIMESTAMP WITH TIME ZONE,
    description__c TEXT,
    type__c VARCHAR(255),
    creature_region__c VARCHAR(18),
    
    -- Processing metadata
    sf_extracted_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    sf_processing_run_id UUID,
    sf_last_modified TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for creature
CREATE INDEX IF NOT EXISTS idx_creature_id ON creature (id);
CREATE INDEX IF NOT EXISTS idx_creature_extracted ON creature (sf_extracted_at);
CREATE INDEX IF NOT EXISTS idx_creature_run_id ON creature (sf_processing_run_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_creature_sf_unique ON creature (id, sf_processing_run_id);

COMMENT ON TABLE creature IS 'Data from Salesforce custom object Creature__c (Creature)';
COMMENT ON COLUMN creature.pg_id IS 'PostgreSQL primary key';
COMMENT ON COLUMN creature.id IS 'Salesforce record ID';
COMMENT ON COLUMN creature.sf_extracted_at IS 'Timestamp when record was extracted from Salesforce';
COMMENT ON COLUMN creature.sf_processing_run_id IS 'UUID of the extraction run';

-- Table for Salesforce custom object: EnCrypt_DecryptC__c (EnCrypt_DecryptC)
-- Records in Salesforce: 6
CREATE TABLE IF NOT EXISTS encrypt_decryptc (
    -- PostgreSQL primary key
    pg_id BIGSERIAL PRIMARY KEY,
    
    -- Salesforce fields
    id VARCHAR(18),
    ownerid VARCHAR(18) NOT NULL,
    isdeleted BOOLEAN NOT NULL,
    name VARCHAR(255),
    createddate TIMESTAMP WITH TIME ZONE NOT NULL,
    createdbyid VARCHAR(18) NOT NULL,
    lastmodifieddate TIMESTAMP WITH TIME ZONE NOT NULL,
    lastmodifiedbyid VARCHAR(18) NOT NULL,
    systemmodstamp TIMESTAMP WITH TIME ZONE NOT NULL,
    
    -- Processing metadata
    sf_extracted_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    sf_processing_run_id UUID,
    sf_last_modified TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for encrypt_decryptc
CREATE INDEX IF NOT EXISTS idx_encrypt_decryptc_id ON encrypt_decryptc (id);
CREATE INDEX IF NOT EXISTS idx_encrypt_decryptc_extracted ON encrypt_decryptc (sf_extracted_at);
CREATE INDEX IF NOT EXISTS idx_encrypt_decryptc_run_id ON encrypt_decryptc (sf_processing_run_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_encrypt_decryptc_sf_unique ON encrypt_decryptc (id, sf_processing_run_id);

COMMENT ON TABLE encrypt_decryptc IS 'Data from Salesforce custom object EnCrypt_DecryptC__c (EnCrypt_DecryptC)';
COMMENT ON COLUMN encrypt_decryptc.pg_id IS 'PostgreSQL primary key';
COMMENT ON COLUMN encrypt_decryptc.id IS 'Salesforce record ID';
COMMENT ON COLUMN encrypt_decryptc.sf_extracted_at IS 'Timestamp when record was extracted from Salesforce';
COMMENT ON COLUMN encrypt_decryptc.sf_processing_run_id IS 'UUID of the extraction run';

-- Table for Salesforce custom object: Region__c (Region)
-- Records in Salesforce: 5
CREATE TABLE IF NOT EXISTS region (
    -- PostgreSQL primary key
    pg_id BIGSERIAL PRIMARY KEY,
    
    -- Salesforce fields
    id VARCHAR(18),
    ownerid VARCHAR(18) NOT NULL,
    isdeleted BOOLEAN NOT NULL,
    name VARCHAR(255),
    createddate TIMESTAMP WITH TIME ZONE NOT NULL,
    createdbyid VARCHAR(18) NOT NULL,
    lastmodifieddate TIMESTAMP WITH TIME ZONE NOT NULL,
    lastmodifiedbyid VARCHAR(18) NOT NULL,
    systemmodstamp TIMESTAMP WITH TIME ZONE NOT NULL,
    lastvieweddate TIMESTAMP WITH TIME ZONE,
    lastreferenceddate TIMESTAMP WITH TIME ZONE,
    common_monster__c VARCHAR(255),
    description__c TEXT,
    
    -- Processing metadata
    sf_extracted_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    sf_processing_run_id UUID,
    sf_last_modified TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for region
CREATE INDEX IF NOT EXISTS idx_region_id ON region (id);
CREATE INDEX IF NOT EXISTS idx_region_extracted ON region (sf_extracted_at);
CREATE INDEX IF NOT EXISTS idx_region_run_id ON region (sf_processing_run_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_region_sf_unique ON region (id, sf_processing_run_id);

COMMENT ON TABLE region IS 'Data from Salesforce custom object Region__c (Region)';
COMMENT ON COLUMN region.pg_id IS 'PostgreSQL primary key';
COMMENT ON COLUMN region.id IS 'Salesforce record ID';
COMMENT ON COLUMN region.sf_extracted_at IS 'Timestamp when record was extracted from Salesforce';
COMMENT ON COLUMN region.sf_processing_run_id IS 'UUID of the extraction run';

-- Table for Salesforce custom object: Castle__c (Castle)
-- Records in Salesforce: 2
CREATE TABLE IF NOT EXISTS castle (
    -- PostgreSQL primary key
    pg_id BIGSERIAL PRIMARY KEY,
    
    -- Salesforce fields
    id VARCHAR(18),
    ownerid VARCHAR(18) NOT NULL,
    isdeleted BOOLEAN NOT NULL,
    name VARCHAR(255),
    createddate TIMESTAMP WITH TIME ZONE NOT NULL,
    createdbyid VARCHAR(18) NOT NULL,
    lastmodifieddate TIMESTAMP WITH TIME ZONE NOT NULL,
    lastmodifiedbyid VARCHAR(18) NOT NULL,
    systemmodstamp TIMESTAMP WITH TIME ZONE NOT NULL,
    lastvieweddate TIMESTAMP WITH TIME ZONE,
    lastreferenceddate TIMESTAMP WITH TIME ZONE,
    
    -- Processing metadata
    sf_extracted_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    sf_processing_run_id UUID,
    sf_last_modified TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for castle
CREATE INDEX IF NOT EXISTS idx_castle_id ON castle (id);
CREATE INDEX IF NOT EXISTS idx_castle_extracted ON castle (sf_extracted_at);
CREATE INDEX IF NOT EXISTS idx_castle_run_id ON castle (sf_processing_run_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_castle_sf_unique ON castle (id, sf_processing_run_id);

COMMENT ON TABLE castle IS 'Data from Salesforce custom object Castle__c (Castle)';
COMMENT ON COLUMN castle.pg_id IS 'PostgreSQL primary key';
COMMENT ON COLUMN castle.id IS 'Salesforce record ID';
COMMENT ON COLUMN castle.sf_extracted_at IS 'Timestamp when record was extracted from Salesforce';
COMMENT ON COLUMN castle.sf_processing_run_id IS 'UUID of the extraction run';

-- Table for Salesforce custom object: cvcs__c (cvcs)
-- Records in Salesforce: 2
CREATE TABLE IF NOT EXISTS cvcs (
    -- PostgreSQL primary key
    pg_id BIGSERIAL PRIMARY KEY,
    
    -- Salesforce fields
    id VARCHAR(18),
    isdeleted BOOLEAN NOT NULL,
    name VARCHAR(255) NOT NULL,
    setupownerid VARCHAR(18),
    createddate TIMESTAMP WITH TIME ZONE NOT NULL,
    createdbyid VARCHAR(18) NOT NULL,
    lastmodifieddate TIMESTAMP WITH TIME ZONE NOT NULL,
    lastmodifiedbyid VARCHAR(18) NOT NULL,
    systemmodstamp TIMESTAMP WITH TIME ZONE NOT NULL,
    c1__c NUMERIC(18,2),
    c2__c NUMERIC(18,2),
    c3__c NUMERIC(18,2),
    
    -- Processing metadata
    sf_extracted_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    sf_processing_run_id UUID,
    sf_last_modified TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for cvcs
CREATE INDEX IF NOT EXISTS idx_cvcs_id ON cvcs (id);
CREATE INDEX IF NOT EXISTS idx_cvcs_extracted ON cvcs (sf_extracted_at);
CREATE INDEX IF NOT EXISTS idx_cvcs_run_id ON cvcs (sf_processing_run_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_cvcs_sf_unique ON cvcs (id, sf_processing_run_id);

COMMENT ON TABLE cvcs IS 'Data from Salesforce custom object cvcs__c (cvcs)';
COMMENT ON COLUMN cvcs.pg_id IS 'PostgreSQL primary key';
COMMENT ON COLUMN cvcs.id IS 'Salesforce record ID';
COMMENT ON COLUMN cvcs.sf_extracted_at IS 'Timestamp when record was extracted from Salesforce';
COMMENT ON COLUMN cvcs.sf_processing_run_id IS 'UUID of the extraction run';

-- Table for Salesforce custom object: Requisition__c (Requisition)
-- Records in Salesforce: 2
CREATE TABLE IF NOT EXISTS requisition (
    -- PostgreSQL primary key
    pg_id BIGSERIAL PRIMARY KEY,
    
    -- Salesforce fields
    id VARCHAR(18),
    isdeleted BOOLEAN NOT NULL,
    name VARCHAR(255) NOT NULL,
    createddate TIMESTAMP WITH TIME ZONE NOT NULL,
    createdbyid VARCHAR(18) NOT NULL,
    lastmodifieddate TIMESTAMP WITH TIME ZONE NOT NULL,
    lastmodifiedbyid VARCHAR(18) NOT NULL,
    systemmodstamp TIMESTAMP WITH TIME ZONE NOT NULL,
    lastactivitydate DATE,
    lastvieweddate TIMESTAMP WITH TIME ZONE,
    lastreferenceddate TIMESTAMP WITH TIME ZONE,
    castle__c VARCHAR(18) NOT NULL,
    description__c TEXT NOT NULL,
    quantity__c NUMERIC(18,2),
    resource__c VARCHAR(18) NOT NULL,
    approved__c BOOLEAN NOT NULL,
    
    -- Processing metadata
    sf_extracted_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    sf_processing_run_id UUID,
    sf_last_modified TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for requisition
CREATE INDEX IF NOT EXISTS idx_requisition_id ON requisition (id);
CREATE INDEX IF NOT EXISTS idx_requisition_extracted ON requisition (sf_extracted_at);
CREATE INDEX IF NOT EXISTS idx_requisition_run_id ON requisition (sf_processing_run_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_requisition_sf_unique ON requisition (id, sf_processing_run_id);

COMMENT ON TABLE requisition IS 'Data from Salesforce custom object Requisition__c (Requisition)';
COMMENT ON COLUMN requisition.pg_id IS 'PostgreSQL primary key';
COMMENT ON COLUMN requisition.id IS 'Salesforce record ID';
COMMENT ON COLUMN requisition.sf_extracted_at IS 'Timestamp when record was extracted from Salesforce';
COMMENT ON COLUMN requisition.sf_processing_run_id IS 'UUID of the extraction run';


-- Grant permissions
GRANT USAGE ON SCHEMA custom_objects TO sfadmin;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA custom_objects TO sfadmin;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA custom_objects TO sfadmin;

-- Function to refresh all custom object tables
CREATE OR REPLACE FUNCTION custom_objects.refresh_all_objects()
RETURNS TABLE (
    table_name TEXT,
    old_count BIGINT,
    new_count BIGINT,
    updated_at TIMESTAMP WITH TIME ZONE
) AS $$
DECLARE
    rec RECORD;
    old_count BIGINT;
    new_count BIGINT;
BEGIN
    -- Loop through all custom object tables
    FOR rec IN 
        SELECT schemaname, tablename 
        FROM pg_tables 
        WHERE schemaname = 'custom_objects'
    LOOP
        -- Get current count
        EXECUTE format('SELECT COUNT(*) FROM %I.%I', rec.schemaname, rec.tablename) INTO old_count;
        
        -- Return stats (in real implementation, this would trigger extraction)
        RETURN QUERY SELECT 
            rec.tablename::TEXT,
            old_count,
            old_count, -- placeholder
            NOW();
    END LOOP;
END;
$$ LANGUAGE plpgsql;

-- Create a view to monitor custom object data freshness
CREATE OR REPLACE VIEW custom_objects.data_freshness AS
SELECT 
    schemaname,
    tablename,
    n_tup_ins as total_records,
    n_tup_upd as updated_records,
    last_analyze,
    last_autoanalyze
FROM pg_stat_user_tables
WHERE schemaname = 'custom_objects'
ORDER BY n_tup_ins DESC;

COMMENT ON VIEW custom_objects.data_freshness IS 'Monitor data freshness and statistics for custom object tables';

-- Create summary function for custom objects statistics
CREATE OR REPLACE FUNCTION custom_objects.get_summary_stats()
RETURNS TABLE (
    object_name TEXT,
    record_count BIGINT,
    last_extracted TIMESTAMP WITH TIME ZONE,
    extraction_runs BIGINT
) AS $$
BEGIN
    -- This is a template function - would be dynamically generated based on actual tables
    RETURN QUERY SELECT 
        'template'::TEXT,
        0::BIGINT,
        NOW(),
        0::BIGINT
    WHERE FALSE; -- Returns empty result set as template
END;
$$ LANGUAGE plpgsql;

COMMENT ON FUNCTION custom_objects.get_summary_stats() IS 'Get summary statistics for all custom object tables';
