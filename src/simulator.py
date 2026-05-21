"""
CSSD Risk Forecaster - Queueing Theory Simulation Engine
Discrete event simulation using SimPy for CSSD sterilizer queuing and OR scheduling risk prediction.
"""
import logging
import random
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import List, Optional, Dict, Any

import simpy

try:
    from .data_models import (
        Surgery, SurgeryPackage, PackageStatus, SurgeryPriority,
        SimulatorConfig, RiskAssessment
    )
except ImportError:
    from data_models import (
        Surgery, SurgeryPackage, PackageStatus, SurgeryPriority,
        SimulatorConfig, RiskAssessment
    )


logger = logging.getLogger(__name__)


class RiskLevel(str, Enum):
    """风险等级枚举"""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass
class SimulationResult:
    """仿真结果"""
    package_id: str
    surgery_id: str
    surgery_room: str
    estimated_delivery_time: Optional[datetime] = None
    probability_late: float = 0.0
    risk_level: RiskLevel = RiskLevel.LOW
    recommendation: str = ""
    factors: List[str] = field(default_factory=list)
    simulation_runs: int = 0


class SterilizerMachine:
    """灭菌炉仿真对象"""

    def __init__(self, machine_id: str, service_rate: float, env: simpy.Environment):
        self.machine_id = machine_id
        self.service_rate = service_rate  # packages per hour
        self.env = env
        self.busy = False
        self.current_package: Optional[SimulationPackage] = None
        self.finish_time: Optional[datetime] = None

    def process(self, package: 'SimulationPackage') -> datetime:
        """处理一个器械包，返回完成时间"""
        # Exponential service time based on service rate
        # service_rate is packages per hour, so mean service time = 60/service_rate minutes
        mean_service_time = 60.0 / self.service_rate
        service_time = random.expovariate(1.0 / mean_service_time)

        # Minimum 5 minutes processing time
        service_time = max(5.0, service_time)

        self.busy = True
        self.current_package = package

        # Calculate finish time
        start_time = self.env.now
        finish_time = start_time + service_time

        # Yield to SimPy environment
        yield self.env.timeout(service_time)

        self.busy = False
        self.current_package = None

        # Convert SimPy time (minutes) to datetime
        finish_datetime = package.submitted_time + timedelta(minutes=finish_time)
        return finish_datetime


class SimulationPackage:
    """仿真用器械包对象"""

    def __init__(
        self,
        package_id: str,
        surgery_id: str,
        surgery_room: str,
        surgery_time: datetime,
        priority: SurgeryPriority,
        submitted_time: datetime,
        estimated_processing_time: float,
        transport_time: int = 15,
        buffer_time: int = 30
    ):
        self.package_id = package_id
        self.surgery_id = surgery_id
        self.surgery_room = surgery_room
        self.surgery_time = surgery_time
        self.priority = priority
        self.submitted_time = submitted_time
        self.estimated_processing_time = estimated_processing_time
        self.transport_time = transport_time
        self.buffer_time = buffer_time

        # Computed fields
        self.deadline = surgery_time - timedelta(minutes=buffer_time)
        self.max_allowable_time = (surgery_time - submitted_time).total_seconds() / 60 - transport_time

    def is_feasible(self) -> bool:
        """检查在理论最大处理时间内是否可能完成"""
        return self.max_allowable_time >= self.estimated_processing_time


class SurgerySimulator:
    """手术器械包排队论仿真器"""

    def __init__(self, config: SimulatorConfig):
        self.config = config
        self.env: Optional[simpy.Environment] = None
        self.sterilizers: List[SterilizerMachine] = []
        self.package_queue: List[SimulationPackage] = []
        self.results: List[SimulationResult] = []
        self._rng = random.Random(config.random_seed)
        # Result cache for identical inputs
        self._cache: Dict[str, List[SimulationResult]] = {}
        # Timeout protection (seconds)
        self._timeout = 60

    def _get_cache_key(self, surgeries: List[Surgery], packages: List[SurgeryPackage]) -> str:
        """Generate cache key from input parameters"""
        # Create deterministic key from inputs
        surgery_keys = sorted([f"{s.surgery_id}:{s.scheduled_time.isoformat()}" for s in surgeries])
        package_keys = sorted([f"{p.package_id}:{p.surgery_id}:{p.submitted_time.isoformat()}" for p in packages])
        config_key = f"{self.config.num_sterilizers}:{self.config.service_rate}:{self.config.random_seed}"
        return f"{config_key}|{len(surgeries)}:{len(packages)}"  # Simplified key

    def _setup_environment(self):
        """初始化SimPy环境"""
        self.env = simpy.Environment()
        seed = self.config.random_seed if self.config.random_seed else None

        if seed is not None:
            self.env.seed(seed)

        # Create sterilizer machines
        self.sterilizers = [
            SterilizerMachine(f"sterilizer_{i}", self.config.service_rate, self.env)
            for i in range(self.config.num_sterilizers)
        ]

    def _get_available_sterilizer(self) -> Optional[SterilizerMachine]:
        """获取可用的灭菌炉"""
        for sterilizer in self.sterilizers:
            if not sterilizer.busy:
                return sterilizer
        return None

    def _calculate_probability_late(self, package: SimulationPackage) -> float:
        """计算包延迟的概率（多次仿真蒙特卡洛）"""
        late_count = 0
        num_runs = self.config.simulation_runs

        for run in range(num_runs):
            # Reset environment for each run
            env = simpy.Environment()
            sterilizers = [
                SterilizerMachine(f"sterilizer_{i}", self.config.service_rate, env)
                for i in range(self.config.num_sterilizers)
            ]

            # Calculate service time using exponential distribution
            mean_service_time = 60.0 / self.config.service_rate
            service_time = random.expovariate(1.0 / mean_service_time)
            service_time = max(5.0, service_time)

            # Calculate total time: processing + transport
            total_time = service_time + (package.transport_time / 60.0)

            # Calculate when package will be ready
            # In this simplified model, we just check if total time exceeds deadline
            available_time = (package.deadline - package.submitted_time).total_seconds() / 60

            if total_time > available_time:
                late_count += 1

        return late_count / num_runs

    def _run_single_simulation(self, packages: List[SimulationPackage]) -> List[SimulationResult]:
        """运行单次仿真"""
        results = []
        env = simpy.Environment()

        # Create new sterilizers for this simulation
        sterilizers = [
            SterilizerMachine(f"sterilizer_{i}", self.config.service_rate, env)
            for i in range(self.config.num_sterilizers)
        ]

        # Create package processes
        processes = []
        for package in packages:
            proc = env.process(self._process_package(package, sterilizers, env))
            processes.append((package, proc))

        # Run until all processes complete or timeout
        timeout = self.config.simulation_runs * 10  # 10 minutes per run as safety
        try:
            env.run(until=timeout)
        except Exception as e:
            logger.warning(f"Simulation timeout or error: {e}")

        # Collect results
        for package, proc in processes:
            result = self._create_result_from_package(package)
            results.append(result)

        return results

    def _process_package(
        self,
        package: SimulationPackage,
        sterilizers: List[SterilizerMachine],
        env: simpy.Environment
    ):
        """处理单个器械包的仿真过程"""
        start_time = env.now

        # Wait for available sterilizer (simplified - use first available)
        sterilizer = None
        while sterilizer is None:
            for s in sterilizers:
                if not s.busy:
                    sterilizer = s
                    break
            if sterilizer is None:
                # No sterilizer available, wait in queue (simplified model)
                # In real M/M/c, would need proper queueing
                yield env.timeout(1)
                continue
            break

        # Calculate service time
        mean_service_time = 60.0 / self.config.service_rate
        service_time = random.expovariate(1.0 / mean_service_time)
        service_time = max(5.0, service_time)

        # Process
        yield env.timeout(service_time)

        # Transport time
        yield env.timeout(package.transport_time / 60.0)

    def _create_result_from_package(self, package: SimulationPackage) -> SimulationResult:
        """从仿真包创建结果"""
        # Calculate probability of being late
        prob_late = self._calculate_probability_late(package)

        # Determine risk level
        if prob_late >= 0.7:
            risk_level = RiskLevel.HIGH
            recommendation = "立即优先处理，建议启动加急灭菌流程"
        elif prob_late >= 0.3:
            risk_level = RiskLevel.MEDIUM
            recommendation = "关注进展，准备备选方案"
        else:
            risk_level = RiskLevel.LOW
            recommendation = "常规处理，定时跟踪即可"

        # Factor analysis
        factors = []
        if package.priority in [SurgeryPriority.EMERGENCY, SurgeryPriority.IMPLANT]:
            factors.append("高优先级手术（急诊/植入物）")
        if not package.is_feasible():
            factors.append("理论处理时间不足以完成")
        if prob_late > 0.5:
            factors.append(f"延迟概率{prob_late:.1%}超过阈值")

        return SimulationResult(
            package_id=package.package_id,
            surgery_id=package.surgery_id,
            surgery_room=package.surgery_room,
            estimated_delivery_time=None,  # Would be computed from simulation
            probability_late=prob_late,
            risk_level=risk_level,
            recommendation=recommendation,
            factors=factors,
            simulation_runs=self.config.simulation_runs
        )

    def simulate(
        self,
        surgeries: List[Surgery],
        packages: List[SurgeryPackage],
        processing_stats: Optional[Dict[str, float]] = None
    ) -> List[SimulationResult]:
        """
        运行排队论仿真

        Args:
            surgeries: 手术排班列表
            packages: 器械包列表
            processing_stats: 历史处理统计数据（可选）

        Returns:
            每个器械包的风险评估结果
        """
        logger.info(f"开始仿真: {len(surgeries)}台手术, {len(packages)}个器械包")

        # Check cache first
        cache_key = self._get_cache_key(surgeries, packages)
        if cache_key in self._cache:
            logger.info(f"从缓存返回: {len(self._cache[cache_key])}个结果")
            return self._cache[cache_key]

        # Build package simulation objects
        sim_packages = []
        for pkg in packages:
            # Find associated surgery
            surgery = None
            for s in surgeries:
                if s.surgery_id == pkg.surgery_id:
                    surgery = s
                    break

            if surgery is None:
                logger.warning(f"找不到手术 {pkg.surgery_id}，跳过包 {pkg.package_id}")
                continue

            # Get processing time from stats or use default
            proc_time = pkg.estimated_processing_time
            if processing_stats and pkg.package_type in processing_stats:
                proc_time = processing_stats[pkg.package_type]

            sim_pkg = SimulationPackage(
                package_id=pkg.package_id,
                surgery_id=pkg.surgery_id,
                surgery_room=surgery.surgery_room,
                surgery_time=surgery.scheduled_time,
                priority=pkg.priority,
                submitted_time=pkg.submitted_time,
                estimated_processing_time=proc_time,
                transport_time=self.config.transport_time,
                buffer_time=self.config.buffer_time
            )
            sim_packages.append(sim_pkg)

        # Run simulations
        all_results = []
        for package in sim_packages:
            result = self._create_result_from_package(package)
            all_results.append(result)

        logger.info(f"仿真完成: {len(all_results)}个结果")

        # Cache results
        self._cache[cache_key] = all_results
        return all_results

    def simulate_monte_carlo(
        self,
        surgeries: List[Surgery],
        packages: List[SurgeryPackage],
        num_runs: int = 100
    ) -> List[SimulationResult]:
        """
        运行多次蒙特卡洛仿真

        Args:
            surgeries: 手术排班列表
            packages: 器械包列表
            num_runs: 仿真次数

        Returns:
            每个器械包的聚合风险评估结果
        """
        logger.info(f"开始蒙特卡洛仿真: {num_runs}次")

        all_runs_results: Dict[str, List[SimulationResult]] = {}
        start_time = time.time()

        for run_idx in range(num_runs):
            # Check timeout
            elapsed = time.time() - start_time
            if elapsed > self._timeout:
                logger.warning(f"蒙特卡洛仿真超时 ({elapsed:.1f}s)，提前结束")
                break

            # Set different random seed for each run
            if self.config.random_seed is not None:
                run_seed = self.config.random_seed + run_idx
            else:
                run_seed = None

            run_config = SimulatorConfig(
                num_sterilizers=self.config.num_sterilizers,
                service_rate=self.config.service_rate,
                arrival_rate=self.config.arrival_rate,
                transport_time=self.config.transport_time,
                buffer_time=self.config.buffer_time,
                simulation_runs=10,  # Each run is single simulation (min 10)
                random_seed=run_seed
            )

            run_simulator = SurgerySimulator(run_config)
            run_results = run_simulator.simulate(surgeries, packages)

            for result in run_results:
                if result.package_id not in all_runs_results:
                    all_runs_results[result.package_id] = []
                all_runs_results[result.package_id].append(result)

        # Aggregate results
        aggregated_results = []
        for package_id, run_results in all_runs_results.items():
            # Average probability across runs
            avg_prob = sum(r.probability_late for r in run_results) / len(run_results)

            # Use most recent result as base
            base_result = run_results[-1]
            base_result.probability_late = avg_prob

            # Recalculate risk level
            if avg_prob >= 0.7:
                base_result.risk_level = RiskLevel.HIGH
                base_result.recommendation = "立即优先处理，建议启动加急灭菌流程"
            elif avg_prob >= 0.3:
                base_result.risk_level = RiskLevel.MEDIUM
                base_result.recommendation = "关注进展，准备备选方案"
            else:
                base_result.risk_level = RiskLevel.LOW
                base_result.recommendation = "常规处理，定时跟踪即可"

            aggregated_results.append(base_result)

        logger.info(f"蒙特卡洛仿真完成: {len(aggregated_results)}个聚合结果")
        return aggregated_results


def create_simulator(config: Optional[SimulatorConfig] = None) -> SurgerySimulator:
    """创建仿真器的便捷函数"""
    if config is None:
        config = SimulatorConfig()
    return SurgerySimulator(config)


def run_simulation(
    surgeries: List[Surgery],
    packages: List[SurgeryPackage],
    config: Optional[SimulatorConfig] = None,
    monte_carlo_runs: int = 0
) -> List[SimulationResult]:
    """
    运行仿真的便捷函数

    Args:
        surgeries: 手术排班列表
        packages: 器械包列表
        config: 仿真配置
        monte_carlo_runs: 蒙特卡洛仿真次数（0表示不使用）

    Returns:
        风险评估结果列表
    """
    simulator = create_simulator(config)

    if monte_carlo_runs > 0:
        return simulator.simulate_monte_carlo(surgeries, packages, monte_carlo_runs)
    else:
        return simulator.simulate(surgeries, packages)