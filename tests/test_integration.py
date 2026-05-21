"""
CSSD Risk Forecaster - Integration Tests
Tests the end-to-end flow from CSV data loading through simulation to risk assessment.
"""
import pytest
import os
import sys
from pathlib import Path

# Add src to path for direct execution
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.data_loader import CSVLoader, DataFrameLoader
from src.simulator import create_simulator, SimulatorConfig
from src.risk_engine import RiskEngine, RiskLevel
from src.data_models import SurgeryPriority, PackageStatus


class TestIntegration:
    """End-to-end integration tests"""

    @pytest.fixture
    def data_dir(self):
        """Get data directory path"""
        return project_root / "data"

    @pytest.fixture
    def csv_loader(self):
        """Create CSV loader instance"""
        return CSVLoader()

    @pytest.fixture
    def simulator_config(self):
        """Create simulator configuration"""
        return SimulatorConfig(
            num_sterilizers=2,
            service_rate=6.0,
            simulation_runs=10,  # Reduced for faster testing
            transport_time=15,
            buffer_time=30,
            random_seed=42
        )

    @pytest.fixture
    def risk_engine(self):
        """Create risk engine instance"""
        return RiskEngine()

    def test_csv_loading(self, data_dir, csv_loader):
        """Test CSV data loading"""
        surgeries_path = data_dir / "mock_surgeries.csv"
        packages_path = data_dir / "mock_packages.csv"

        surgeries = csv_loader.load_surgeries(str(surgeries_path))
        packages = csv_loader.load_packages(str(packages_path))

        assert len(surgeries) == 5, f"Expected 5 surgeries, got {len(surgeries)}"
        assert len(packages) == 10, f"Expected 10 packages, got {len(packages)}"

        # Check surgery data
        assert surgeries[0].surgery_id == "SURG001"
        assert surgeries[0].surgery_room == "OR1"
        assert surgeries[0].priority == SurgeryPriority.ROUTINE

        # Check package data
        assert packages[0].package_id == "PKG001"
        assert packages[0].surgery_id == "SURG001"
        assert packages[0].status == PackageStatus.PENDING

    def test_simulation_flow(self, data_dir, csv_loader, simulator_config):
        """Test simulation flow"""
        surgeries_path = data_dir / "mock_surgeries.csv"
        packages_path = data_dir / "mock_packages.csv"

        surgeries = csv_loader.load_surgeries(str(surgeries_path))
        packages = csv_loader.load_packages(str(packages_path))

        simulator = create_simulator(simulator_config)
        results = simulator.simulate(surgeries, packages)

        assert len(results) > 0, "Expected at least one simulation result"

        # Check result structure
        for result in results:
            assert result.package_id is not None
            assert result.surgery_id is not None
            assert 0 <= result.probability_late <= 1.0

    def test_risk_assessment_flow(self, data_dir, csv_loader, simulator_config, risk_engine):
        """Test complete risk assessment flow"""
        surgeries_path = data_dir / "mock_surgeries.csv"
        packages_path = data_dir / "mock_packages.csv"

        # Load data
        surgeries = csv_loader.load_surgeries(str(surgeries_path))
        packages = csv_loader.load_packages(str(packages_path))

        # Run simulation
        simulator = create_simulator(simulator_config)
        sim_results = simulator.simulate(surgeries, packages)

        # Build input dictionaries
        priorities = {pkg.package_id: pkg.priority for pkg in packages}
        package_statuses = {pkg.package_id: pkg.status for pkg in packages}
        buffer_times = {pkg.package_id: simulator_config.buffer_time for pkg in packages}

        # Assess risks
        risk_results = risk_engine.assess_batch(
            simulation_results=sim_results,
            priorities=priorities,
            package_statuses=package_statuses,
            buffer_times=buffer_times
        )

        assert len(risk_results) > 0, "Expected at least one risk result"

        # Check risk assessment results
        high_risk = sum(1 for r in risk_results if r.risk_level == RiskLevel.HIGH)
        medium_risk = sum(1 for r in risk_results if r.risk_level == RiskLevel.MEDIUM)
        low_risk = sum(1 for r in risk_results if r.risk_level == RiskLevel.LOW)

        print(f"\nRisk distribution: HIGH={high_risk}, MEDIUM={medium_risk}, LOW={low_risk}")
        print(f"Total risk assessments: {len(risk_results)}")

        # Verify all results have required fields
        for result in risk_results:
            assert result.package_id is not None
            assert result.recommendation is not None
            assert len(result.factors) >= 0

    def test_end_to_end_with_mock_data(self, data_dir, csv_loader, simulator_config, risk_engine):
        """Test complete end-to-end flow with mock data"""
        surgeries_path = data_dir / "mock_surgeries.csv"
        packages_path = data_dir / "mock_packages.csv"

        # Load surgeries
        surgeries = csv_loader.load_surgeries(str(surgeries_path))
        assert len(surgeries) == 5

        # Load packages
        packages = csv_loader.load_packages(str(packages_path))
        assert len(packages) == 10

        # Run simulation
        simulator = create_simulator(simulator_config)
        sim_results = simulator.simulate(surgeries, packages)

        # Build dictionaries
        priorities = {pkg.package_id: pkg.priority for pkg in packages}
        package_statuses = {pkg.package_id: pkg.status for pkg in packages}
        buffer_times = {pkg.package_id: simulator_config.buffer_time for pkg in packages}

        # Assess risks
        risk_results = risk_engine.assess_batch(
            simulation_results=sim_results,
            priorities=priorities,
            package_statuses=package_statuses,
            buffer_times=buffer_times
        )

        # Verify we have results for all packages that were simulated
        result_package_ids = {r.package_id for r in risk_results}
        expected_package_ids = {r.package_id for r in sim_results}

        assert result_package_ids == expected_package_ids, \
            f"Result package IDs {result_package_ids} != expected {expected_package_ids}"

        # Verify risk levels are assigned
        for result in risk_results:
            assert result.risk_level in [RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW]

        print("\nEnd-to-end test completed successfully")
        print(f"Processed {len(surgeries)} surgeries and {len(packages)} packages")
        print(f"Generated {len(risk_results)} risk assessments")


class TestAPIIntegration:
    """API integration tests using the FastAPI TestClient"""

    def test_api_server_import(self):
        """Test that API server module can be imported"""
        # Note: We don't start the actual server here to avoid port binding issues
        # This just verifies all imports work
        from src.api_server import app, RiskAssessmentRequest, RiskAssessmentResponse
        assert app is not None
        assert RiskAssessmentRequest is not None
        assert RiskAssessmentResponse is not None

    def test_request_response_models(self):
        """Test request/response models are properly defined"""
        from src.api_server import (
            RiskItem,
            RiskAssessmentRequest,
            RiskAssessmentResponse,
            SurgeryRiskResponse
        )

        # Test RiskItem
        risk_item = RiskItem(
            package_id="PKG001",
            surgery_id="SURG001",
            surgery_room="OR1",
            risk_level="high",
            probability=0.85,
            buffer_time=15,
            recommendation="立即优先处理",
            factors=["急诊手术", "缓冲时间不足"]
        )
        assert risk_item.package_id == "PKG001"
        assert risk_item.risk_level == "high"

        # Test RiskAssessmentResponse
        response = RiskAssessmentResponse(
            total=10,
            high_risk=3,
            medium_risk=4,
            low_risk=3,
            risks=[risk_item],
            simulation_time_ms=150.5
        )
        assert response.total == 10
        assert response.high_risk == 3


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])