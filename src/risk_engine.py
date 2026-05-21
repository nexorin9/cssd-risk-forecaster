"""
CSSD Risk Forecaster - Risk Assessment Rule Engine
Calculates risk levels based on simulation outputs and configurable rules.
"""
import json
import logging
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import List, Optional, Dict, Any

try:
    from .data_models import SurgeryPriority, PackageStatus
    from .simulator import SimulationResult, RiskLevel as SimRiskLevel
except ImportError:
    from data_models import SurgeryPriority, PackageStatus
    from simulator import SimulationResult, RiskLevel as SimRiskLevel


logger = logging.getLogger(__name__)


class RiskLevel(str, Enum):
    """风险等级枚举"""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"

    @classmethod
    def from_sim_level(cls, level: SimRiskLevel) -> 'RiskLevel':
        """从仿真风险等级转换"""
        mapping = {
            SimRiskLevel.HIGH: cls.HIGH,
            SimRiskLevel.MEDIUM: cls.MEDIUM,
            SimRiskLevel.LOW: cls.LOW,
        }
        return mapping.get(level, cls.LOW)


@dataclass
class RiskThresholds:
    """风险阈值配置"""
    high_probability: float = 0.7      # 高风险概率阈值
    medium_probability: float = 0.3    # 中风险概率阈值
    high_buffer_minutes: int = 15     # 高风险缓冲时间阈值（分钟）
    medium_buffer_minutes: int = 30   # 中风险缓冲时间阈值（分钟）
    priority_boost_urgent: float = 1.3   # 紧急手术风险系数
    priority_boost_emergency: float = 1.5 # 急诊手术风险系数
    priority_boost_implant: float = 1.4   # 植入物手术风险系数

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'RiskThresholds':
        """从字典创建阈值配置"""
        return cls(
            high_probability=data.get('high_probability', 0.7),
            medium_probability=data.get('medium_probability', 0.3),
            high_buffer_minutes=data.get('high_buffer_minutes', 15),
            medium_buffer_minutes=data.get('medium_buffer_minutes', 30),
            priority_boost_urgent=data.get('priority_boost_urgent', 1.3),
            priority_boost_emergency=data.get('priority_boost_emergency', 1.5),
            priority_boost_implant=data.get('priority_boost_implant', 1.4),
        )

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            'high_probability': self.high_probability,
            'medium_probability': self.medium_probability,
            'high_buffer_minutes': self.high_buffer_minutes,
            'medium_buffer_minutes': self.medium_buffer_minutes,
            'priority_boost_urgent': self.priority_boost_urgent,
            'priority_boost_emergency': self.priority_boost_emergency,
            'priority_boost_implant': self.priority_boost_implant,
        }


@dataclass
class RiskAssessmentResult:
    """风险评估结果"""
    package_id: str
    surgery_id: str
    surgery_room: str
    risk_level: RiskLevel
    probability: float
    adjusted_probability: float  # 经优先级调整后的概率
    buffer_time: int  # 剩余缓冲时间（分钟）
    recommendation: str
    factors: List[str] = field(default_factory=list)
    raw_simulation_result: Optional[SimulationResult] = None


class RiskEngine:
    """风险评估规则引擎"""

    def __init__(self, thresholds: Optional[RiskThresholds] = None):
        self.thresholds = thresholds or RiskThresholds()
        self._rules_version: str = "1.0"

    def load_thresholds_from_file(self, config_path: str) -> bool:
        """从JSON文件加载风险阈值配置"""
        path = Path(config_path)
        if not path.exists():
            logger.warning(f"风险阈值配置文件不存在: {config_path}，使用默认配置")
            return False

        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            self.thresholds = RiskThresholds.from_dict(data)
            logger.info(f"成功加载风险阈值配置: {config_path}")
            return True
        except (json.JSONDecodeError, KeyError) as e:
            logger.warning(f"风险阈值配置解析错误: {e}，使用默认配置")
            return False

    def save_thresholds_to_file(self, config_path: str) -> bool:
        """保存风险阈值配置到文件"""
        path = Path(config_path)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(self.thresholds.to_dict(), f, indent=2, ensure_ascii=False)
            logger.info(f"成功保存风险阈值配置: {config_path}")
            return True
        except Exception as e:
            logger.error(f"保存风险阈值配置失败: {e}")
            return False

    def _get_priority_boost(self, priority: SurgeryPriority) -> float:
        """获取手术优先级风险系数"""
        boost_map = {
            SurgeryPriority.ROUTINE: 1.0,
            SurgeryPriority.URGENT: self.thresholds.priority_boost_urgent,
            SurgeryPriority.EMERGENCY: self.thresholds.priority_boost_emergency,
            SurgeryPriority.IMPLANT: self.thresholds.priority_boost_implant,
        }
        return boost_map.get(priority, 1.0)

    def _calculate_adjusted_probability(
        self,
        raw_probability: float,
        priority: SurgeryPriority,
        buffer_time: int
    ) -> float:
        """计算经调整后的风险概率"""
        # 基础概率
        adjusted = raw_probability

        # 优先级加权
        priority_boost = self._get_priority_boost(priority)
        adjusted = min(1.0, adjusted * priority_boost)

        # 缓冲时间惩罚
        if buffer_time < self.thresholds.high_buffer_minutes:
            # 缓冲时间严重不足，概率上调
            shortage_ratio = (self.thresholds.high_buffer_minutes - buffer_time) / self.thresholds.high_buffer_minutes
            adjusted = min(1.0, adjusted + shortage_ratio * 0.3)
        elif buffer_time < self.thresholds.medium_buffer_minutes:
            # 缓冲时间不足，概率小幅上调
            shortage_ratio = (self.thresholds.medium_buffer_minutes - buffer_time) / self.thresholds.medium_buffer_minutes
            adjusted = min(1.0, adjusted + shortage_ratio * 0.15)

        return adjusted

    def _determine_risk_level(self, adjusted_probability: float) -> RiskLevel:
        """根据调整后的概率确定风险等级"""
        if adjusted_probability >= self.thresholds.high_probability:
            return RiskLevel.HIGH
        elif adjusted_probability >= self.thresholds.medium_probability:
            return RiskLevel.MEDIUM
        else:
            return RiskLevel.LOW

    def _generate_recommendation(self, risk_level: RiskLevel, factors: List[str]) -> str:
        """生成处理建议"""
        if risk_level == RiskLevel.HIGH:
            base = "立即优先处理，建议启动加急灭菌流程"
        elif risk_level == RiskLevel.MEDIUM:
            base = "关注进展，准备备选方案"
        else:
            base = "常规处理，定时跟踪即可"

        # 添加关键因素说明
        if factors:
            key_factors = "; ".join(factors[:2])  # 最多添加2个关键因素
            return f"{base}。关键因素：{key_factors}"
        return base

    def assess_risk(
        self,
        simulation_result: SimulationResult,
        priority: SurgeryPriority,
        package_status: PackageStatus,
        buffer_time: int
    ) -> RiskAssessmentResult:
        """
        评估单个器械包的风险

        Args:
            simulation_result: 仿真结果
            priority: 手术优先级
            package_status: 器械包当前状态
            buffer_time: 剩余缓冲时间（分钟）

        Returns:
            风险评估结果
        """
        factors: List[str] = []

        # 原始概率
        raw_probability = simulation_result.probability_late

        # 计算调整后的概率
        adjusted_probability = self._calculate_adjusted_probability(
            raw_probability, priority, buffer_time
        )

        # 优先级因素
        if priority == SurgeryPriority.EMERGENCY:
            factors.append("急诊手术")
        elif priority == SurgeryPriority.IMPLANT:
            factors.append("植入物手术")
        elif priority == SurgeryPriority.URGENT:
            factors.append("紧急手术")

        # 缓冲时间因素
        if buffer_time < self.thresholds.high_buffer_minutes:
            factors.append(f"缓冲时间严重不足({buffer_time}分钟)")
        elif buffer_time < self.thresholds.medium_buffer_minutes:
            factors.append(f"缓冲时间不足({buffer_time}分钟)")

        # 包状态因素
        if package_status == PackageStatus.IN_PROCESSING:
            factors.append("包正在处理中")
        elif package_status == PackageStatus.URGENT:
            factors.append("包已标记为加急")

        # 原始仿真因素
        factors.extend(simulation_result.factors[:2])  # 最多添加2个

        # 确定风险等级
        risk_level = self._determine_risk_level(adjusted_probability)

        # 生成建议
        recommendation = self._generate_recommendation(risk_level, factors)

        return RiskAssessmentResult(
            package_id=simulation_result.package_id,
            surgery_id=simulation_result.surgery_id,
            surgery_room=simulation_result.surgery_room,
            risk_level=risk_level,
            probability=raw_probability,
            adjusted_probability=adjusted_probability,
            buffer_time=buffer_time,
            recommendation=recommendation,
            factors=factors,
            raw_simulation_result=simulation_result
        )

    def assess_batch(
        self,
        simulation_results: List[SimulationResult],
        priorities: Dict[str, SurgeryPriority],  # package_id -> priority
        package_statuses: Dict[str, PackageStatus],  # package_id -> status
        buffer_times: Dict[str, int]  # package_id -> buffer_time in minutes
    ) -> List[RiskAssessmentResult]:
        """
        批量评估器械包风险

        Args:
            simulation_results: 仿真结果列表
            priorities: 器械包优先级字典
            package_statuses: 器械包状态字典
            buffer_times: 剩余缓冲时间字典

        Returns:
            批量风险评估结果
        """
        results = []
        for sim_result in simulation_results:
            pkg_id = sim_result.package_id
            priority = priorities.get(pkg_id, SurgeryPriority.ROUTINE)
            status = package_statuses.get(pkg_id, PackageStatus.PENDING)
            buffer = buffer_times.get(pkg_id, 30)  # 默认30分钟缓冲

            result = self.assess_risk(sim_result, priority, status, buffer)
            results.append(result)

        # 按风险等级排序（高 -> 中 -> 低）
        results.sort(key=lambda x: (
            0 if x.risk_level == RiskLevel.HIGH else
            1 if x.risk_level == RiskLevel.MEDIUM else 2
        ))
        return results


def create_risk_engine(config_path: Optional[str] = None) -> RiskEngine:
    """创建风险引擎的便捷函数"""
    engine = RiskEngine()
    if config_path:
        engine.load_thresholds_from_file(config_path)
    return engine