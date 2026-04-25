-- =============================================
-- Secure Distributed System - Database Schema
-- =============================================

CREATE DATABASE IF NOT EXISTS audit_db;
USE audit_db;

-- =============================================
-- Table: request_states
-- Tracks the lifecycle of each request
-- =============================================
CREATE TABLE IF NOT EXISTS request_states (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    request_id    VARCHAR(36)  NOT NULL,          -- UUID
    state         ENUM(
                    'RECEIVED',
                    'AUTHENTICATED',
                    'QUEUED',
                    'CONSUMED',
                    'PROCESSED',
                    'FAILED'
                  ) NOT NULL,
    service_name  VARCHAR(50)  NOT NULL,
    timestamp     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    notes         TEXT,
    INDEX idx_request_id (request_id),
    INDEX idx_state      (state)
);

-- =============================================
-- Table: audit_logs
-- Full audit trail for every action/event
-- =============================================
CREATE TABLE IF NOT EXISTS audit_logs (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    timestamp     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    service_name  VARCHAR(50)  NOT NULL,
    request_id    VARCHAR(36),                    -- NULL for system events
    action        VARCHAR(100) NOT NULL,
    status        ENUM('success', 'failure') NOT NULL,
    source        VARCHAR(50)  NOT NULL,          -- 'client' or service name
    details       JSON,                           -- extra metadata
    INDEX idx_request_id (request_id),
    INDEX idx_service    (service_name),
    INDEX idx_timestamp  (timestamp)
);
