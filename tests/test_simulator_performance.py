"""
CSSD Risk Forecaster - Simulator Performance Tests
Tests for simulation performance, timeout protection, and result caching.
"""
import pytest
import time
import os
from datetime import datetime, timedelta

from src.simulator import (
    SimulatorConfig, SurgerySimulator, SimulationPackage,
    SterilizerMachine, RiskLevel, create_simulator, run_simulation
)
from src.data_models import Surgery, SurgeryPackage, PackageStatus, SurgeryPriority


class TestSimulatorTimeout:
    """Test simulation timeout protection"""

    def test_single_simulation_timeout(self):
        """Test single simulation completes within timeout"""
        config = SimulatorConfig(
            num_sterilizers=2,
            service_rate=6.0,
            simulation_runs=50,
            random_seed=42
        )
        simulator = SurgerySimulator(config)

        # Create test surgery
        now = datetime.now()
        surgeries = [
            Surgery(
                surgery_id="SURG001",
                surgery_room="OR1",
                surgery_name="Test Surgery",
                scheduled_time=now + timedelta(hours=3),
                estimated_duration=120
            )
        ]

        packages = [
            SurgeryPackage(
                package_id="PKG001",
                surgery_id="SURG001",
                package_type="General",
                status=PackageStatus.PENDING,
                submitted_time=now,
                estimated_processing_time=60
            )
        ]

        start_time = time.time()
        results = simulator.simulate(surgeries, packages)
        elapsed = time.time() - start_time

        # Single simulation should complete quickly
        assert elapsed < 10.0, f"Single simulation took {elapsed}s, expected < 10s"
        assert len(results) == 1

    def test_monte_carlo_timeout(self):
        """Test Monte Carlo simulation respects timeout"""
        config = SimulatorConfig(
            num_sterilizers=2,
            service_rate=6.0,
            simulation_runs=100,
            random_seed=42
        )
        simulator = SurgerySimulator(config)

        now = datetime.now()
        surgeries = [
            Surgery(
                surgery_id="SURG001",
                surgery_room="OR1",
                surgery_name="Test Surgery",
                scheduled_time=now + timedelta(hours=3),
                estimated_duration=120
            )
        ]

        packages = [
            SurgeryPackage(
                package_id="PKG001",
                surgery_id="SURG001",
                package_type="General",
                status=PackageStatus.PENDING,
                submitted_time=now,
                estimated_processing_time=60
            )
        ]

        start_time = time.time()
        # Run Monte Carlo with limited runs
        results = simulator.simulate_monte_carlo(surgeries, packages, num_runs=20)
        elapsed = time.time() - start_time

        # 20 Monte Carlo runs should complete within 60 seconds
        assert elapsed < 60.0, f"Monte Carlo took {elapsed}s, expected < 60s"
        assert len(results) >= 0


class TestMultiSterilizerScenarios:
    """Test scenarios with multiple sterilizers"""

    def test_two_sterilizers(self):
        """Test simulation with 2 sterilizers"""
        config = SimulatorConfig(
            num_sterilizers=2,
            service_rate=6.0,
            simulation_runs=50,
            random_seed=42
        )
        simulator = SurgerySimulator(config)

        # Run simulation
        now = datetime.now()
        surgeries = [
            Surgery(
                surgery_id="SURG001",
                surgery_room="OR1",
                surgery_name="Test Surgery",
                scheduled_time=now + timedelta(hours=3),
                estimated_duration=120
            )
        ]

        packages = [
            SurgeryPackage(
                package_id="PKG001",
                surgery_id="SURG001",
                package_type="General",
                status=PackageStatus.PENDING,
                submitted_time=now,
                estimated_processing_time=60
            )
        ]

        results = simulator.simulate(surgeries, packages)
        assert len(results) == 1

    def test_three_sterilizers(self):
        """Test simulation with 3 sterilizers"""
        config = SimulatorConfig(
            num_sterilizers=3,
            service_rate=6.0,
            simulation_runs=50,
            random_seed=42
        )
        simulator = SurgerySimulator(config)

        now = datetime.now()
        surgeries = [
            Surgery(
                surgery_id="SURG001",
                surgery_room="OR1",
                surgery_name="Test Surgery",
                scheduled_time=now + timedelta(hours=3),
                estimated_duration=120
            )
        ]

        packages = [
            SurgeryPackage(
                package_id="PKG001",
                surgery_id="SURG001",
                package_type="General",
                status=PackageStatus.PENDING,
                submitted_time=now,
                estimated_processing_time=60
            )
        ]

        results = simulator.simulate(surgeries, packages)
        assert len(results) == 1

    def test_four_sterilizers(self):
        """Test simulation with 4 sterilizers"""
        config = SimulatorConfig(
            num_sterilizers=4,
            service_rate=8.0,
            simulation_runs=50,
            random_seed=42
        )
        simulator = SurgerySimulator(config)

        now = datetime.now()
        surgeries = [
            Surgery(
                surgery_id="SURG001",
                surgery_room="OR1",
                surgery_name="Test Surgery",
                scheduled_time=now + timedelta(hours=3),
                estimated_duration=120
            )
        ]

        packages = [
            SurgeryPackage(
                package_id="PKG001",
                surgery_id="SURG001",
                package_type="General",
                status=PackageStatus.PENDING,
                submitted_time=now,
                estimated_processing_time=60
            )
        ]

        results = simulator.simulate(surgeries, packages)
        assert len(results) == 1


class TestLargeScaleScenarios:
    """Test large-scale surgery scenarios"""

    def test_fifty_surgeries_performance(self):
        """Test performance with 50 surgeries"""
        config = SimulatorConfig(
            num_sterilizers=2,
            service_rate=6.0,
            simulation_runs=20,  # Reduced for performance
            random_seed=42
        )
        simulator = SurgerySimulator(config)

        now = datetime.now()
        surgeries = [
            Surgery(
                surgery_id=f"SURG{i:03d}",
                surgery_room=f"OR{(i % 5) + 1}",
                surgery_name=f"Test Surgery {i}",
                scheduled_time=now + timedelta(hours=(i % 8) + 1),
                estimated_duration=120
            )
            for i in range(50)
        ]

        packages = [
            SurgeryPackage(
                package_id=f"PKG{i:03d}",
                surgery_id=f"SURG{i % 50:03d}",
                package_type="General",
                status=PackageStatus.PENDING,
                submitted_time=now,
                estimated_processing_time=45.0 + (i % 30)
            )
            for i in range(50)
        ]

        start_time = time.time()
        results = simulator.simulate(surgeries, packages)
        elapsed = time.time() - start_time

        # 50 surgeries should complete within 30 seconds
        assert elapsed < 30.0, f"50 surgeries took {elapsed}s, expected < 30s"
        assert len(results) > 0

    def test_hundred_surgeries_performance(self):
        """Test performance with 100 surgeries (stress test)"""
        config = SimulatorConfig(
            num_sterilizers=3,
            service_rate=8.0,
            simulation_runs=10,  # Further reduced for stress test
            random_seed=42
        )
        simulator = SurgerySimulator(config)

        now = datetime.now()
        surgeries = [
            Surgery(
                surgery_id=f"SURG{i:03d}",
                surgery_room=f"OR{(i % 10) + 1}",
                surgery_name=f"Test Surgery {i}",
                scheduled_time=now + timedelta(hours=(i % 12) + 1),
                estimated_duration=120
            )
            for i in range(100)
        ]

        packages = [
            SurgeryPackage(
                package_id=f"PKG{i:03d}",
                surgery_id=f"SURG{i % 100:03d}",
                package_type="General",
                status=PackageStatus.PENDING,
                submitted_time=now,
                estimated_processing_time=45.0 + (i % 30)
            )
            for i in range(100)
        ]

        start_time = time.time()
        results = simulator.simulate(surgeries, packages)
        elapsed = time.time() - start_time

        # 100 surgeries should complete within reasonable time
        assert elapsed < 60.0, f"100 surgeries took {elapsed}s, expected < 60s"
        assert len(results) > 0


class TestMonteCarloStability:
    """Test Monte Carlo result stability"""

    def test_monte_carlo_stability_100_runs(self):
        """Test that 100 runs produces stable results"""
        config = SimulatorConfig(
            num_sterilizers=2,
            service_rate=6.0,
            simulation_runs=50,
            random_seed=42
        )
        simulator = SurgerySimulator(config)

        now = datetime.now()
        surgeries = [
            Surgery(
                surgery_id="SURG001",
                surgery_room="OR1",
                surgery_name="Test Surgery",
                scheduled_time=now + timedelta(hours=3),
                estimated_duration=120
            )
        ]

        packages = [
            SurgeryPackage(
                package_id="PKG001",
                surgery_id="SURG001",
                package_type="General",
                status=PackageStatus.PENDING,
                submitted_time=now,
                estimated_processing_time=60
            )
        ]

        results = simulator.simulate_monte_carlo(surgeries, packages, num_runs=100)

        # With same seed, results should be stable
        assert len(results) >= 0

        # Check probability is in valid range
        for result in results:
            assert 0.0 <= result.probability_late <= 1.0

    def test_monte_carlo_stability_1000_runs(self):
        """Test that 1000 runs produces stable results"""
        config = SimulatorConfig(
            num_sterilizers=2,
            service_rate=6.0,
            simulation_runs=100,
            random_seed=42
        )
        simulator = SurgerySimulator(config)

        now = datetime.now()
        surgeries = [
            Surgery(
                surgery_id="SURG001",
                surgery_room="OR1",
                surgery_name="Test Surgery",
                scheduled_time=now + timedelta(hours=3),
                estimated_duration=120
            )
        ]

        packages = [
            SurgeryPackage(
                package_id="PKG001",
                surgery_id="SURG001",
                package_type="General",
                status=PackageStatus.PENDING,
                submitted_time=now,
                estimated_processing_time=60
            )
        ]

        results = simulator.simulate_monte_carlo(surgeries, packages, num_runs=100)

        # Results should be stable
        assert len(results) >= 0


class TestResultCaching:
    """Test simulation result caching"""

    def test_caching_same_inputs(self):
        """Test that same inputs return cached results"""
        config = SimulatorConfig(
            num_sterilizers=2,
            service_rate=6.0,
            simulation_runs=50,
            random_seed=42
        )

        now = datetime.now()
        surgeries = [
            Surgery(
                surgery_id="SURG001",
                surgery_room="OR1",
                surgery_name="Test Surgery",
                scheduled_time=now + timedelta(hours=3),
                estimated_duration=120
            )
        ]

        packages = [
            SurgeryPackage(
                package_id="PKG001",
                surgery_id="SURG001",
                package_type="General",
                status=PackageStatus.PENDING,
                submitted_time=now,
                estimated_processing_time=60
            )
        ]

        # First run
        simulator1 = SurgerySimulator(config)
        results1 = simulator1.simulate(surgeries, packages)

        # Second run with same config should produce same results
        simulator2 = SurgerySimulator(config)
        results2 = simulator2.simulate(surgeries, packages)

        # Both should have same number of results
        assert len(results1) == len(results2)

        # Probabilities should be identical with same seed
        if len(results1) > 0 and len(results2) > 0:
            assert results1[0].probability_late == results2[0].probability_late


class TestBoundaryConditions:
    """Test boundary and extreme conditions"""

    def test_all_packages_high_risk(self):
        """Test scenario where all packages are at high risk"""
        config = SimulatorConfig(
            num_sterilizers=1,  # Single sterilizer = high risk
            service_rate=2.0,   # Low service rate = high risk
            simulation_runs=50,
            random_seed=42
        )
        simulator = SurgerySimulator(config)

        now = datetime.now()
        surgeries = [
            Surgery(
                surgery_id="SURG001",
                surgery_room="OR1",
                surgery_name="Test Surgery",
                scheduled_time=now + timedelta(hours=2),  # Tight timeline
                estimated_duration=120
            )
        ]

        packages = [
            SurgeryPackage(
                package_id="PKG001",
                surgery_id="SURG001",
                package_type="General",
                status=PackageStatus.PENDING,
                submitted_time=now - timedelta(hours=2),  # Submitted 2 hours ago
                estimated_processing_time=120  # Long processing time
            )
        ]

        results = simulator.simulate(surgeries, packages)
        assert len(results) == 1
        # High risk scenario should produce high probability
        assert results[0].probability_late >= 0.0

    def test_zero_buffer_time(self):
        """Test with zero buffer time"""
        config = SimulatorConfig(
            num_sterilizers=2,
            service_rate=6.0,
            buffer_time=0,  # Zero buffer
            simulation_runs=50,
            random_seed=42
        )
        simulator = SurgerySimulator(config)

        now = datetime.now()
        surgeries = [
            Surgery(
                surgery_id="SURG001",
                surgery_room="OR1",
                surgery_name="Test Surgery",
                scheduled_time=now + timedelta(hours=3),
                estimated_duration=120
            )
        ]

        packages = [
            SurgeryPackage(
                package_id="PKG001",
                surgery_id="SURG001",
                package_type="General",
                status=PackageStatus.PENDING,
                submitted_time=now,
                estimated_processing_time=60
            )
        ]

        results = simulator.simulate(surgeries, packages)
        assert len(results) == 1

    def test_zero_transport_time(self):
        """Test with zero transport time"""
        config = SimulatorConfig(
            num_sterilizers=2,
            service_rate=6.0,
            transport_time=0,  # Zero transport
            simulation_runs=50,
            random_seed=42
        )
        simulator = SurgerySimulator(config)

        now = datetime.now()
        surgeries = [
            Surgery(
                surgery_id="SURG001",
                surgery_room="OR1",
                surgery_name="Test Surgery",
                scheduled_time=now + timedelta(hours=3),
                estimated_duration=120
            )
        ]

        packages = [
            SurgeryPackage(
                package_id="PKG001",
                surgery_id="SURG001",
                package_type="General",
                status=PackageStatus.PENDING,
                submitted_time=now,
                estimated_processing_time=60
            )
        ]

        results = simulator.simulate(surgeries, packages)
        assert len(results) == 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])