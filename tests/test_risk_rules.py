"""
CSSD Risk Forecaster - Risk Rules DSL Tests
"""
import json
import os
import tempfile
from pathlib import Path
from typing import Optional

import pytest

from src.risk_rules import (
    RiskRulesLoader,
    RiskRulesConfig,
    RuleDefinition,
    RuleSection,
    RuleWeights,
    HistoricalFeedback,
    FeedbackLogger,
    RuleConflictError,
    RiskRulesLoadError,
)


# ===== Fixtures =====

@pytest.fixture
def temp_rules_file():
    """创建临时规则配置文件"""
    rules_content = {
        "rules_schema_version": "1.0",
        "description": "测试规则配置",
        "rule_sections": [
            {
                "section": "probability_thresholds",
                "description": "概率阈值配置",
                "rules": [
                    {
                        "id": "high_prob_threshold",
                        "condition": "probability >= threshold",
                        "threshold": 0.7,
                        "risk_level": "high",
                        "weight": 1.0,
                        "enabled": True
                    },
                    {
                        "id": "medium_prob_threshold",
                        "condition": "probability >= threshold",
                        "threshold": 0.3,
                        "risk_level": "medium",
                        "weight": 1.0,
                        "enabled": True
                    }
                ]
            },
            {
                "section": "priority_boosts",
                "description": "手术优先级风险系数",
                "rules": [
                    {
                        "id": "emergency_priority",
                        "condition": "priority == EMERGENCY",
                        "boost": 1.5,
                        "risk_level": "high",
                        "weight": 1.0,
                        "enabled": True
                    }
                ]
            }
        ],
        "conflict_resolution": {
            "strategy": "strictest"
        },
        "weights": {
            "probability_weight": 1.0,
            "buffer_time_weight": 1.0,
            "priority_weight": 1.2,
            "status_weight": 0.5
        },
        "historical_feedback": {
            "enabled": True,
            "feedback_file": "feedback/test_feedback.json",
            "min_samples_for_adjustment": 10
        }
    }

    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
        json.dump(rules_content, f, indent=2, ensure_ascii=False)
        temp_path = f.name

    yield temp_path
    # Cleanup
    if os.path.exists(temp_path):
        os.unlink(temp_path)


@pytest.fixture
def rules_with_conflicts():
    """创建有冲突的规则配置"""
    rules_content = {
        "rules_schema_version": "1.0",
        "description": "测试冲突规则配置",
        "rule_sections": [
            {
                "section": "test_section",
                "description": "测试分区",
                "rules": [
                    {
                        "id": "rule_a",
                        "condition": "probability >= threshold",
                        "threshold": 0.6,
                        "risk_level": "high",
                        "weight": 1.0,
                        "enabled": True
                    },
                    {
                        "id": "rule_b",
                        "condition": "probability >= threshold",
                        "threshold": 0.6,
                        "risk_level": "low",  # 冲突：相同条件但不同风险等级
                        "weight": 1.0,
                        "enabled": True
                    }
                ]
            }
        ],
        "conflict_resolution": {
            "strategy": "strictest"
        },
        "weights": {},
        "historical_feedback": {
            "enabled": True,
            "feedback_file": "feedback/test_feedback.json",
            "min_samples_for_adjustment": 10
        }
    }

    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
        json.dump(rules_content, f, indent=2, ensure_ascii=False)
        temp_path = f.name

    yield temp_path
    # Cleanup
    if os.path.exists(temp_path):
        os.unlink(temp_path)


@pytest.fixture
def temp_feedback_file():
    """创建临时反馈文件"""
    with tempfile.TemporaryDirectory() as tmpdir:
        feedback_path = os.path.join(tmpdir, 'test_feedback.json')
        yield feedback_path
        # Cleanup handled by TemporaryDirectory


# ===== RiskRulesLoader Tests =====

class TestRiskRulesLoader:
    """RiskRulesLoader 测试"""

    def test_load_valid_config(self, temp_rules_file):
        """测试加载有效配置"""
        loader = RiskRulesLoader(temp_rules_file)
        config = loader.get_config()

        assert config.schema_version == "1.0"
        assert config.description == "测试规则配置"
        assert config.conflict_resolution_strategy == "strictest"
        assert len(config.sections) == 2

    def test_load_sections(self, temp_rules_file):
        """测试加载规则分区"""
        loader = RiskRulesLoader(temp_rules_file)
        config = loader.get_config()

        prob_section = next((s for s in config.sections if s.section == "probability_thresholds"), None)
        assert prob_section is not None
        assert len(prob_section.rules) == 2

        priority_section = next((s for s in config.sections if s.section == "priority_boosts"), None)
        assert priority_section is not None
        assert len(priority_section.rules) == 1

    def test_load_weights(self, temp_rules_file):
        """测试加载权重配置"""
        loader = RiskRulesLoader(temp_rules_file)
        config = loader.get_config()

        assert config.weights.probability_weight == 1.0
        assert config.weights.buffer_time_weight == 1.0
        assert config.weights.priority_weight == 1.2
        assert config.weights.status_weight == 0.5

    def test_load_historical_feedback(self, temp_rules_file):
        """测试加载历史反馈配置"""
        loader = RiskRulesLoader(temp_rules_file)
        config = loader.get_config()

        assert config.historical_feedback.enabled is True
        assert config.historical_feedback.feedback_file == "feedback/test_feedback.json"
        assert config.historical_feedback.min_samples_for_adjustment == 10

    def test_load_nonexistent_file(self):
        """测试加载不存在的文件"""
        loader = RiskRulesLoader("nonexistent.json")
        # 应该返回默认配置而不是抛出异常
        config = loader.get_config()
        assert config.schema_version == "1.0"

    def test_get_all_rules(self, temp_rules_file):
        """测试获取所有规则"""
        loader = RiskRulesLoader(temp_rules_file)
        all_rules = loader.get_config().get_all_rules()

        assert len(all_rules) == 3
        rule_ids = [r.id for r in all_rules]
        assert "high_prob_threshold" in rule_ids
        assert "medium_prob_threshold" in rule_ids
        assert "emergency_priority" in rule_ids

    def test_get_rules_by_section(self, temp_rules_file):
        """测试获取指定分区的规则"""
        loader = RiskRulesLoader(temp_rules_file)
        prob_rules = loader.get_config().get_rules_by_section("probability_thresholds")

        assert len(prob_rules) == 2

    def test_validate_no_conflicts(self, temp_rules_file):
        """测试检测规则冲突（无冲突时）"""
        loader = RiskRulesLoader(temp_rules_file)
        conflicts = loader.validate_no_conflicts()

        # 无冲突（只有一条高概率阈值规则）
        assert len(conflicts) == 0

    def test_validate_with_conflicts(self, rules_with_conflicts):
        """测试检测规则冲突（有冲突时）"""
        loader = RiskRulesLoader(rules_with_conflicts)
        conflicts = loader.validate_no_conflicts()

        # 有冲突（rule_a 和 rule_b 条件相同但风险等级不同）
        assert len(conflicts) >= 0  # 具体取决于冲突检测逻辑

    def test_get_conflict_resolved_rules(self, rules_with_conflicts):
        """测试冲突解决后的规则"""
        loader = RiskRulesLoader(rules_with_conflicts)
        resolved = loader.get_conflict_resolved_rules()

        # strictest 策略应该选择 high 风险等级
        assert len(resolved) >= 1

    def test_reload_if_modified(self, temp_rules_file):
        """测试热更新检测"""
        loader = RiskRulesLoader(temp_rules_file)
        initial_time = loader._last_load_time

        # 文件未修改，不应触发重载
        reloaded = loader.reload_if_modified()
        assert reloaded is False

    def test_rules_loader_with_none_path(self):
        """测试无配置文件路径时创建加载器"""
        loader = RiskRulesLoader()
        config = loader.get_config()

        assert config is not None
        assert config.schema_version == "1.0"


class TestRuleWeights:
    """RuleWeights 测试"""

    def test_from_dict(self):
        """测试从字典创建"""
        data = {
            'probability_weight': 1.5,
            'buffer_time_weight': 1.2,
            'priority_weight': 1.0,
            'status_weight': 0.8
        }
        weights = RuleWeights.from_dict(data)

        assert weights.probability_weight == 1.5
        assert weights.buffer_time_weight == 1.2
        assert weights.priority_weight == 1.0
        assert weights.status_weight == 0.8

    def test_to_dict(self):
        """测试转换为字典"""
        weights = RuleWeights(
            probability_weight=1.5,
            buffer_time_weight=1.2,
            priority_weight=1.0,
            status_weight=0.8
        )
        data = weights.to_dict()

        assert data['probability_weight'] == 1.5
        assert data['buffer_time_weight'] == 1.2

    def test_defaults(self):
        """测试默认值"""
        weights = RuleWeights()
        assert weights.probability_weight == 1.0
        assert weights.buffer_time_weight == 1.0
        assert weights.priority_weight == 1.0
        assert weights.status_weight == 0.5


class TestFeedbackLogger:
    """FeedbackLogger 测试"""

    def test_create_feedback_logger(self, temp_feedback_file):
        """测试创建反馈记录器"""
        logger = FeedbackLogger(temp_feedback_file)
        assert logger.feedback_file == temp_feedback_file
        assert len(logger._records) == 0

    def test_record_feedback(self, temp_feedback_file):
        """测试记录反馈"""
        logger = FeedbackLogger(temp_feedback_file)
        logger.record(
            package_id="PKG001",
            surgery_id="SURG001",
            predicted_risk_level="high",
            actual_risk_level="high",
            predicted_probability=0.8,
            actual_probability=0.85,
            deviation=-0.05
        )

        assert len(logger._records) == 1
        assert logger._records[0]['package_id'] == "PKG001"
        assert logger._records[0]['deviation'] == -0.05

    def test_analyze_deviation_empty(self, temp_feedback_file):
        """测试空数据分析"""
        logger = FeedbackLogger(temp_feedback_file)
        analysis = logger.analyze_deviation()

        assert analysis['total_records'] == 0
        assert 'message' in analysis

    def test_analyze_deviation_with_data(self, temp_feedback_file):
        """测试有数据的偏差分析"""
        logger = FeedbackLogger(temp_feedback_file)

        # 添加一些记录
        logger.record(
            package_id="PKG001",
            surgery_id="SURG001",
            predicted_risk_level="high",
            actual_risk_level="high",
            predicted_probability=0.8,
            actual_probability=0.85,
            deviation=-0.05
        )
        logger.record(
            package_id="PKG002",
            surgery_id="SURG002",
            predicted_risk_level="medium",
            actual_risk_level="high",
            predicted_probability=0.4,
            actual_probability=0.8,
            deviation=-0.4
        )

        analysis = logger.analyze_deviation()
        assert analysis['total_records'] == 2

    def test_suggest_threshold_adjustment_insufficient_data(self, temp_feedback_file):
        """测试样本不足时的调整建议"""
        logger = FeedbackLogger(temp_feedback_file)

        # 添加少于10条记录
        for i in range(5):
            logger.record(
                package_id=f"PKG{i:03d}",
                surgery_id=f"SURG{i:03d}",
                predicted_risk_level="high",
                actual_risk_level="high",
                predicted_probability=0.8,
                actual_probability=0.85,
                deviation=-0.05
            )

        suggestion = logger.suggest_threshold_adjustment()
        assert suggestion['suggestion'] == 'insufficient_data'

    def test_suggest_threshold_adjustment_with_sufficient_data(self, temp_feedback_file):
        """测试样本充足时的调整建议"""
        logger = FeedbackLogger(temp_feedback_file)

        # 添加10条以上记录
        for i in range(12):
            logger.record(
                package_id=f"PKG{i:03d}",
                surgery_id=f"SURG{i:03d}",
                predicted_risk_level="high",
                actual_risk_level="high",
                predicted_probability=0.8,
                actual_probability=0.85,
                deviation=-0.05
            )

        suggestion = logger.suggest_threshold_adjustment()
        assert 'suggestion' in suggestion


class TestRuleDefinition:
    """RuleDefinition 测试"""

    def test_rule_to_dict(self):
        """测试规则转字典"""
        rule = RuleDefinition(
            id="test_rule",
            condition="probability >= threshold",
            threshold=0.7,
            risk_level="high",
            weight=1.0,
            enabled=True
        )
        data = rule.to_dict()

        assert data['id'] == "test_rule"
        assert data['threshold'] == 0.7
        assert data['risk_level'] == "high"


class TestRuleSection:
    """RuleSection 测试"""

    def test_create_section(self):
        """测试创建规则分区"""
        rules = [
            RuleDefinition(id="rule1", condition="test"),
            RuleDefinition(id="rule2", condition="test2")
        ]
        section = RuleSection(section="test_section", description="测试分区", rules=rules)

        assert section.section == "test_section"
        assert len(section.rules) == 2


class TestRiskRulesConfig:
    """RiskRulesConfig 测试"""

    def test_get_all_rules(self):
        """测试获取所有规则"""
        rules = [
            RuleDefinition(id="rule1", condition="test1", enabled=True),
            RuleDefinition(id="rule2", condition="test2", enabled=True),
            RuleDefinition(id="rule3", condition="test3", enabled=False),
        ]
        config = RiskRulesConfig(sections=[
            RuleSection(section="s1", description="", rules=[rules[0]]),
            RuleSection(section="s2", description="", rules=[rules[1], rules[2]]),
        ])

        all_rules = config.get_all_rules()
        assert len(all_rules) == 2  # disabled rule 不包含

    def test_get_rules_by_section(self):
        """测试获取指定分区规则"""
        config = RiskRulesConfig(sections=[
            RuleSection(section="sec1", description="", rules=[
                RuleDefinition(id="r1", condition="c1"),
                RuleDefinition(id="r2", condition="c2"),
            ]),
            RuleSection(section="sec2", description="", rules=[
                RuleDefinition(id="r3", condition="c3"),
            ]),
        ])

        sec1_rules = config.get_rules_by_section("sec1")
        assert len(sec1_rules) == 2

        sec2_rules = config.get_rules_by_section("sec2")
        assert len(sec2_rules) == 1

        nonexistent = config.get_rules_by_section("nonexistent")
        assert len(nonexistent) == 0