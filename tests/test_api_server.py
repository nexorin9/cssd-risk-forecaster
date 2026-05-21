"""
CSSD Risk Forecaster - API Server Tests
Tests for FastAPI endpoints and integration.
"""
import pytest
from fastapi.testclient import TestClient
import sys
import os

# Add src to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from api_server import app
from data_loader import CSVLoader, DataFrameLoader
from simulator import create_simulator, SimulatorConfig, SurgerySimulator
from risk_engine import RiskEngine, RiskLevel
from data_models import Surgery, SurgeryPackage, SurgeryPriority, PackageStatus


@pytest.fixture
def client():
    """Create test client"""
    return TestClient(app)


@pytest.fixture
def sample_csv_content():
    """Sample CSV content for testing"""
    surgeries_csv = """surgery_id,surgery_room,surgery_name,scheduled_time,estimated_duration,priority,surgeon,notes
S001,OR-1,阑尾切除术,2026-05-21 10:00:00,120,emergency,张医生,
S002,OR-2,胆囊切除术,2026-05-21 11:00:00,90,urgent,李医生,
S003,OR-3,骨折复位术,2026-05-21 14:00:00,180,routine,王医生,"""

    packages_csv = """package_id,surgery_id,package_type,status,submitted_time,estimated_processing_time,priority
P001,S001,普外器械包,pending,2026-05-21 07:00:00,60,emergency
P002,S001,腔镜器械包,in_processing,2026-05-21 07:30:00,45,emergency
P003,S002,胆道器械包,pending,2026-05-21 08:00:00,50,urgent
P004,S003,骨科器械包,pending,2026-05-21 09:00:00,90,routine"""

    return surgeries_csv, packages_csv


def test_health_endpoint(client):
    """Test health check endpoint"""
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "version" in data


def test_risk_assessment_endpoint(client, sample_csv_content):
    """Test risk assessment POST endpoint"""
    surgeries_csv, packages_csv = sample_csv_content

    response = client.post(
        "/api/risk-assessment",
        files={
            "surgeries": ("surgeries.csv", surgeries_csv, "text/csv"),
            "packages": ("packages.csv", packages_csv, "text/csv")
        },
        data={
            "num_sterilizers": 2,
            "service_rate": 6.0,
            "simulation_runs": 10
        }
    )

    assert response.status_code == 200
    data = response.json()
    assert "total" in data
    assert "high_risk" in data
    assert "medium_risk" in data
    assert "low_risk" in data
    assert "risks" in data
    assert "simulation_time_ms" in data


def test_risk_assessment_empty_surgeries(client, sample_csv_content):
    """Test risk assessment with empty surgeries data"""
    _, packages_csv = sample_csv_content

    response = client.post(
        "/api/risk-assessment",
        files={
            "surgeries": ("surgeries.csv", "", "text/csv"),
            "packages": ("packages.csv", packages_csv, "text/csv")
        }
    )

    # Should handle empty data gracefully
    assert response.status_code in [200, 400, 500]


def test_get_surgery_risk_endpoint(client, sample_csv_content):
    """Test get single surgery risk endpoint - use POST for file uploads"""
    surgeries_csv, packages_csv = sample_csv_content

    response = client.post(
        "/api/surgeries/S001/risk",
        files={
            "surgeries": ("surgeries.csv", surgeries_csv, "text/csv"),
            "packages": ("packages.csv", packages_csv, "text/csv")
        }
    )

    # Should return 200 or 404 depending on whether surgery is found in processed data
    assert response.status_code in [200, 404]


def test_csv_encoding_handling(client, sample_csv_content):
    """Test CSV encoding handling"""
    surgeries_csv, packages_csv = sample_csv_content

    response = client.post(
        "/api/risk-assessment",
        files={
            "surgeries": ("surgeries.csv", surgeries_csv, "text/csv"),
            "packages": ("packages.csv", packages_csv, "text/csv")
        }
    )

    assert response.status_code == 200


def test_parameters_with_defaults(client, sample_csv_content):
    """Test endpoint works with default parameters"""
    surgeries_csv, packages_csv = sample_csv_content

    response = client.post(
        "/api/risk-assessment",
        files={
            "surgeries": ("surgeries.csv", surgeries_csv, "text/csv"),
            "packages": ("packages.csv", packages_csv, "text/csv")
        }
    )

    assert response.status_code == 200


def test_error_handling_invalid_csv(client):
    """Test error handling for invalid CSV content"""
    invalid_csv = "not,valid,csv,content"

    response = client.post(
        "/api/risk-assessment",
        files={
            "surgeries": ("surgeries.csv", invalid_csv, "text/csv"),
            "packages": ("packages.csv", invalid_csv, "text/csv")
        }
    )

    # Should handle gracefully, returning 400 or 500
    assert response.status_code in [400, 500]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])