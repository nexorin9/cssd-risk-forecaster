"""
CSSD Risk Forecaster - Risk Engine Tests
Tests for risk assessment rule engine.
"""
import pytest
from datetime import datetime, timedelta

from src.risk_engine import (
    RiskLevel, RiskThresholds, RiskEngine, RiskAssessmentResult
)
from src.data_models import SurgeryPriority, PackageStatus
from src.simulator import SimulationResult, RiskLevel as SimRiskLevel


class TestRiskThresholds:
    """测试风险阈值配置"""

    def test_default_values(self):
        """测试默认值"""
        thresholds = RiskThresholds()
        assert thresholds.high_probability == 0.7
        assert thresholds.medium_probability == 0.3
        assert thresholds.high_buffer_minutes == 15
        assert thresholds.medium_buffer_minutes == 30

    def test_from_dict(self):
        """测试从字典创建"""
        data = {
            'high_probability': 0.8,
            'medium_probability': 0.4,
            'high_buffer_minutes': 20,
            'medium_buffer_minutes': 40,
            'priority_boost_urgent': 1.5,
            'priority_boost_emergency': 1.8,
            'priority_boost_implant': 1.6,
        }
        thresholds = RiskThresholds.from_dict(data)
        assert thresholds.high_probability == 0.8
        assert thresholds.medium_probability == 0.4
        assert thresholds.priority_boost_emergency == 1.8

    def test_to_dict(self):
        """测试转换为字典"""
        thresholds = RiskThresholds()
        d = thresholds.to_dict()
        assert d['high_probability'] == 0.7
        assert d['medium_probability'] == 0.3


class TestRiskLevel:
    """测试风险等级枚举"""

    def test_from_sim_level(self):
        """测试从仿真等级转换"""
        assert RiskLevel.from_sim_level(SimRiskLevel.HIGH) == RiskLevel.HIGH
        assert RiskLevel.from_sim_level(SimRiskLevel.MEDIUM) == RiskLevel.MEDIUM
        assert RiskLevel.from_sim_level(SimRiskLevel.LOW) == RiskLevel.LOW

    def test_risk_level_order(self):
        """测试风险等级顺序"""
        # HIGH > MEDIUM > LOW
        assert RiskLevel.HIGH != RiskLevel.LOW
        assert RiskLevel.MEDIUM != RiskLevel.HIGH
        assert RiskLevel.LOW != RiskLevel.MEDIUM


class TestRiskEngine:
    """测试风险引擎"""

    def setup_method(self):
        """每个测试前设置"""
        self.engine = RiskEngine()
        self.thresholds = RiskThresholds()

    def _create_mock_simulation_result(
        self,
        prob_late: float,
        factors: list = None
    ) -> SimulationResult:
        """创建模拟仿真结果"""
        return SimulationResult(
            package_id="PKG001",
            surgery_id="SURG001",
            surgery_room="OR-01",
            probability_late=prob_late,
            risk_level=SimRiskLevel.MEDIUM if prob_late >= 0.3 else SimRiskLevel.LOW,
            recommendation="测试建议",
            factors=factors or []
        )

    def test_assess_risk_high_probability(self):
        """测试高概率风险评估"""
        sim_result = self._create_mock_simulation_result(0.8)
        result = self.engine.assess_risk(
            sim_result,
            SurgeryPriority.ROUTINE,
            PackageStatus.PENDING,
            buffer_time=20
        )
        assert result.risk_level == RiskLevel.HIGH
        assert result.probability == 0.8
        assert result.adjusted_probability >= result.probability

    def test_assess_risk_medium_probability(self):
        """测试中概率风险评估"""
        sim_result = self._create_mock_simulation_result(0.5)
        result = self.engine.assess_risk(
            sim_result,
            SurgeryPriority.ROUTINE,
            PackageStatus.PENDING,
            buffer_time=20
        )
        # 0.5 probability, no buffer penalty
        assert result.risk_level in [RiskLevel.MEDIUM, RiskLevel.HIGH]

    def test_assess_risk_low_probability(self):
        """测试低概率风险评估"""
        sim_result = self._create_mock_simulation_result(0.1)
        result = self.engine.assess_risk(
            sim_result,
            SurgeryPriority.ROUTINE,
            PackageStatus.PENDING,
            buffer_time=40
        )
        assert result.risk_level == RiskLevel.LOW
        assert result.probability == 0.1

    def test_assess_risk_emergency_priority_boost(self):
        """测试急诊优先级提升"""
        sim_result = self._create_mock_simulation_result(0.4)
        result = self.engine.assess_risk(
            sim_result,
            SurgeryPriority.EMERGENCY,
            PackageStatus.PENDING,
            buffer_time=20
        )
        # 急诊应该有更高的调整后概率
        assert result.adjusted_probability >= 0.4
        assert "急诊手术" in result.factors

    def test_assess_risk_implant_priority_boost(self):
        """测试植入物优先级提升"""
        sim_result = self._create_mock_simulation_result(0.5)
        result = self.engine.assess_risk(
            sim_result,
            SurgeryPriority.IMPLANT,
            PackageStatus.PENDING,
            buffer_time=10  # 缓冲不足
        )
        assert "植入物手术" in result.factors
        # 缓冲时间不足（10分钟 < 15分钟高风险阈值）
        assert any("缓冲时间" in f for f in result.factors)

    def test_assess_risk_low_buffer_penalty(self):
        """测试缓冲时间不足惩罚"""
        sim_result = self._create_mock_simulation_result(0.3)
        # 缓冲时间严重不足（<15分钟）
        result = self.engine.assess_risk(
            sim_result,
            SurgeryPriority.ROUTINE,
            PackageStatus.PENDING,
            buffer_time=5
        )
        # 应该有缓冲时间因素
        assert any("缓冲时间" in f for f in result.factors)

    def test_assess_risk_recommendations(self):
        """测试建议生成"""
        # 高风险
        sim_result = self._create_mock_simulation_result(0.9)
        result = self.engine.assess_risk(
            sim_result, SurgeryPriority.ROUTINE, PackageStatus.PENDING, 5
        )
        assert "立即优先" in result.recommendation or "加急" in result.recommendation

        # 低风险
        sim_result = self._create_mock_simulation_result(0.1)
        result = self.engine.assess_risk(
            sim_result, SurgeryPriority.ROUTINE, PackageStatus.PENDING, 40
        )
        assert "常规" in result.recommendation or "定时跟踪" in result.recommendation

    def test_assess_batch_multiple_packages(self):
        """测试批量评估"""
        sim_results = [
            self._create_mock_simulation_result(0.9),
            self._create_mock_simulation_result(0.5),
            self._create_mock_simulation_result(0.2),
        ]
        sim_results[0].package_id = "PKG001"
        sim_results[1].package_id = "PKG002"
        sim_results[2].package_id = "PKG003"

        priorities = {
            "PKG001": SurgeryPriority.EMERGENCY,
            "PKG002": SurgeryPriority.ROUTINE,
            "PKG003": SurgeryPriority.ROUTINE,
        }
        statuses = {
            "PKG001": PackageStatus.URGENT,
            "PKG002": PackageStatus.PENDING,
            "PKG003": PackageStatus.PROCESSED,
        }
        buffers = {
            "PKG001": 10,
            "PKG002": 30,
            "PKG003": 45,
        }

        results = self.engine.assess_batch(
            sim_results, priorities, statuses, buffers
        )

        assert len(results) == 3
        # 应该按风险等级排序
        assert results[0].risk_level in [RiskLevel.HIGH]
        assert results[-1].risk_level in [RiskLevel.LOW, RiskLevel.MEDIUM]

    def test_threshold_loading(self, tmp_path):
        """测试阈值配置加载保存"""
        config_file = tmp_path / "risk_thresholds.json"

        # 保存配置
        self.engine.thresholds = RiskThresholds(
            high_probability=0.75,
            medium_probability=0.35
        )
        self.engine.save_thresholds_to_file(str(config_file))

        # 加载配置
        new_engine = RiskEngine()
        new_engine.load_thresholds_from_file(str(config_file))

        assert new_engine.thresholds.high_probability == 0.75
        assert new_engine.thresholds.medium_probability == 0.35

    def test_threshold_loading_nonexistent_file(self):
        """测试加载不存在的配置文件"""
        result = self.engine.load_thresholds_from_file("/nonexistent/path.json")
        assert result is False
        # 应该使用默认配置
        assert self.engine.thresholds.high_probability == 0.7


class TestRiskAssessmentResult:
    """测试风险评估结果模型"""

    def test_result_creation(self):
        """测试结果创建"""
        result = RiskAssessmentResult(
            package_id="PKG001",
            surgery_id="SURG001",
            surgery_room="OR-01",
            risk_level=RiskLevel.HIGH,
            probability=0.8,
            adjusted_probability=0.9,
            buffer_time=10,
            recommendation="立即处理",
            factors=["急诊手术", "缓冲不足"]
        )
        assert result.package_id == "PKG001"
        assert result.risk_level == RiskLevel.HIGH
        assert len(result.factors) == 2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])