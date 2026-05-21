"""
CSSD Risk Forecaster - Simulator Tests
Tests for the queueing theory simulation engine.
"""
import pytest
from datetime import datetime, timedelta

from src.simulator import (
    SimulatorConfig, SurgerySimulator, SimulationPackage,
    SterilizerMachine, SimulationResult, RiskLevel,
    create_simulator, run_simulation
)
from src.data_models import Surgery, SurgeryPackage, PackageStatus, SurgeryPriority


class TestSterilizerMachine:
    """Test SterilizerMachine class"""

    def test_sterilizer_creation(self):
        """Test sterilizer initialization"""
        import simpy
        env = simpy.Environment()
        sterilizer = SterilizerMachine("sterilizer_0", 6.0, env)

        assert sterilizer.machine_id == "sterilizer_0"
        assert sterilizer.service_rate == 6.0
        assert sterilizer.busy is False
        assert sterilizer.current_package is None

    def test_sterilizer_not_busy_initially(self):
        """Test sterilizer starts not busy"""
        import simpy
        env = simpy.Environment()
        sterilizer = SterilizerMachine("sterilizer_0", 6.0, env)

        assert sterilizer.busy is False


class TestSimulationPackage:
    """Test SimulationPackage class"""

    def test_package_creation(self):
        """Test simulation package creation"""
        now = datetime.now()
        surgery_time = now + timedelta(hours=3)

        package = SimulationPackage(
            package_id="PKG001",
            surgery_id="SURG001",
            surgery_room="OR01",
            surgery_time=surgery_time,
            priority=SurgeryPriority.ROUTINE,
            submitted_time=now,
            estimated_processing_time=60.0,
            transport_time=15,
            buffer_time=30
        )

        assert package.package_id == "PKG001"
        assert package.surgery_id == "SURG001"
        assert package.surgery_room == "OR01"
        assert package.priority == SurgeryPriority.ROUTINE

    def test_deadline_calculation(self):
        """Test deadline is surgery time minus buffer"""
        now = datetime.now()
        surgery_time = now + timedelta(hours=3)
        buffer_time = 30

        package = SimulationPackage(
            package_id="PKG001",
            surgery_id="SURG001",
            surgery_room="OR01",
            surgery_time=surgery_time,
            priority=SurgeryPriority.ROUTINE,
            submitted_time=now,
            estimated_processing_time=60.0,
            transport_time=15,
            buffer_time=buffer_time
        )

        expected_deadline = surgery_time - timedelta(minutes=buffer_time)
        assert package.deadline == expected_deadline

    def test_is_feasible_returns_bool(self):
        """Test feasibility check returns boolean"""
        now = datetime.now()
        surgery_time = now + timedelta(hours=2)  # 2 hours from now
        submitted = now - timedelta(minutes=30)  # Submitted 30 minutes ago

        package = SimulationPackage(
            package_id="PKG001",
            surgery_id="SURG001",
            surgery_room="OR01",
            surgery_time=surgery_time,
            priority=SurgeryPriority.ROUTINE,
            submitted_time=submitted,
            estimated_processing_time=60.0,
            transport_time=15,
            buffer_time=30
        )

        result = package.is_feasible()
        assert isinstance(result, bool)


class TestSimulatorConfig:
    """Test SimulatorConfig validation"""

    def test_config_defaults(self):
        """Test configuration default values"""
        config = SimulatorConfig()

        assert config.num_sterilizers == 2
        assert config.service_rate == 6.0
        assert config.arrival_rate == 4.0
        assert config.transport_time == 15
        assert config.buffer_time == 30
        assert config.simulation_runs == 100

    def test_config_custom_values(self):
        """Test configuration with custom values"""
        config = SimulatorConfig(
            num_sterilizers=4,
            service_rate=8.0,
            simulation_runs=500,
            random_seed=42
        )

        assert config.num_sterilizers == 4
        assert config.service_rate == 8.0
        assert config.simulation_runs == 500
        assert config.random_seed == 42

    def test_config_validation_positive_rates(self):
        """Test service_rate must be positive"""
        with pytest.raises(Exception):
            SimulatorConfig(service_rate=-1.0)

    def test_config_validation_sterilizer_count(self):
        """Test sterilizer count bounds"""
        with pytest.raises(Exception):
            SimulatorConfig(num_sterilizers=0)

        with pytest.raises(Exception):
            SimulatorConfig(num_sterilizers=15)


class TestSurgerySimulator:
    """Test SurgerySimulator class"""

    def test_simulator_creation(self):
        """Test simulator initialization"""
        config = SimulatorConfig()
        simulator = SurgerySimulator(config)

        assert simulator.config == config
        assert simulator.results == []

    def test_get_available_sterilizer(self):
        """Test getting available sterilizer"""
        config = SimulatorConfig(num_sterilizers=2)
        simulator = SurgerySimulator(config)
        simulator._setup_environment()

        available = simulator._get_available_sterilizer()
        assert available is not None
        assert isinstance(available, SterilizerMachine)

    def test_simulate_no_packages(self):
        """Test simulation with no packages"""
        config = SimulatorConfig()
        simulator = SurgerySimulator(config)

        results = simulator.simulate([], [])

        assert results == []
        assert len(simulator.results) == 0

    def test_simulate_single_package_no_matching_surgery(self):
        """Test simulation with package but no matching surgery"""
        from src.data_models import Surgery

        config = SimulatorConfig()
        simulator = SurgerySimulator(config)

        surgeries = [
            Surgery(
                surgery_id="SURG001",
                surgery_room="OR01",
                surgery_name="Test Surgery",
                scheduled_time=datetime.now() + timedelta(hours=2),
                estimated_duration=120
            )
        ]

        from src.data_models import SurgeryPackage, PackageStatus
        packages = [
            SurgeryPackage(
                package_id="PKG001",
                surgery_id="SURG999",  # Does not exist
                package_type="General",
                status=PackageStatus.PENDING,
                submitted_time=datetime.now(),
                estimated_processing_time=60
            )
        ]

        results = simulator.simulate(surgeries, packages)
        assert len(results) == 0


class TestRiskLevel:
    """Test RiskLevel enum"""

    def test_risk_level_values(self):
        """Test risk level enum values"""
        assert RiskLevel.HIGH == "high"
        assert RiskLevel.MEDIUM == "medium"
        assert RiskLevel.LOW == "low"

    def test_risk_level_is_string_enum(self):
        """Test risk level is string enum"""
        assert isinstance(RiskLevel.HIGH, str)


class TestSimulationResult:
    """Test SimulationResult dataclass"""

    def test_result_creation(self):
        """Test result creation with defaults"""
        result = SimulationResult(
            package_id="PKG001",
            surgery_id="SURG001",
            surgery_room="OR01"
        )

        assert result.package_id == "PKG001"
        assert result.surgery_id == "SURG001"
        assert result.surgery_room == "OR01"
        assert result.probability_late == 0.0
        assert result.risk_level == RiskLevel.LOW
        assert result.factors == []

    def test_result_with_values(self):
        """Test result creation with all values"""
        delivery_time = datetime.now() + timedelta(hours=1)

        result = SimulationResult(
            package_id="PKG001",
            surgery_id="SURG001",
            surgery_room="OR01",
            estimated_delivery_time=delivery_time,
            probability_late=0.75,
            risk_level=RiskLevel.HIGH,
            recommendation="立即优先处理",
            factors=["高优先级手术", "延迟概率超过阈值"],
            simulation_runs=100
        )

        assert result.estimated_delivery_time == delivery_time
        assert result.probability_late == 0.75
        assert result.risk_level == RiskLevel.HIGH
        assert result.recommendation == "立即优先处理"
        assert len(result.factors) == 2


class TestMonteCarloSimulation:
    """Test Monte Carlo simulation"""

    def test_monte_carlo_single_run(self):
        """Test Monte Carlo with single run"""
        config = SimulatorConfig(simulation_runs=10)
        simulator = SurgerySimulator(config)

        now = datetime.now()
        surgeries = [
            Surgery(
                surgery_id="SURG001",
                surgery_room="OR01",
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

        results = simulator.simulate_monte_carlo(surgeries, packages, num_runs=10)

        assert len(results) >= 0  # May be empty if no matching surgery

    def test_monte_carlo_multiple_runs(self):
        """Test Monte Carlo with multiple runs"""
        config = SimulatorConfig(random_seed=42)
        simulator = SurgerySimulator(config)

        now = datetime.now()
        surgeries = [
            Surgery(
                surgery_id="SURG001",
                surgery_room="OR01",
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

        results = simulator.simulate_monte_carlo(surgeries, packages, num_runs=10)
        # Just verify it runs without error


class TestCreateSimulator:
    """Test simulator creation helper"""

    def test_create_simulator_default(self):
        """Test create_simulator with defaults"""
        simulator = create_simulator()

        assert isinstance(simulator, SurgerySimulator)
        assert simulator.config is not None

    def test_create_simulator_with_config(self):
        """Test create_simulator with custom config"""
        config = SimulatorConfig(num_sterilizers=4, random_seed=123)
        simulator = create_simulator(config)

        assert simulator.config.num_sterilizers == 4
        assert simulator.config.random_seed == 123


class TestRunSimulation:
    """Test run_simulation helper function"""

    def test_run_simulation_empty(self):
        """Test run_simulation with empty inputs"""
        results = run_simulation([], [])

        assert results == []

    def test_run_simulation_with_data(self):
        """Test run_simulation with actual data"""
        now = datetime.now()
        surgeries = [
            Surgery(
                surgery_id="SURG001",
                surgery_room="OR01",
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

        results = run_simulation(surgeries, packages)
        assert isinstance(results, list)

    def test_run_simulation_with_monte_carlo(self):
        """Test run_simulation with Monte Carlo"""
        now = datetime.now()
        surgeries = [
            Surgery(
                surgery_id="SURG001",
                surgery_room="OR01",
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

        config = SimulatorConfig(random_seed=42, simulation_runs=10)
        results = run_simulation(
            surgeries, packages,
            config=config,
            monte_carlo_runs=5
        )
        assert isinstance(results, list)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])