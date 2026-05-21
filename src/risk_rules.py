"""
CSSD Risk Forecaster - Risk Rules DSL Module
Implements configurable rule DSL for risk assessment with hot-reload,
conflict detection, and simplified historical feedback.
"""
import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple

from .data_models import SurgeryPriority, PackageStatus
from .simulator import SimulationResult

logger = logging.getLogger(__name__)


class RuleConflictError(Exception):
    """规则冲突异常"""
    pass


class RiskRulesLoadError(Exception):
    """规则加载异常"""
    pass


@dataclass
class RuleDefinition:
    """规则定义"""
    id: str
    condition: str
    threshold: Optional[float] = None
    boost: Optional[float] = None
    factor: Optional[str] = None
    risk_level: Optional[str] = None
    weight: float = 1.0
    enabled: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            'id': self.id,
            'condition': self.condition,
            'threshold': self.threshold,
            'boost': self.boost,
            'factor': self.factor,
            'risk_level': self.risk_level,
            'weight': self.weight,
            'enabled': self.enabled,
        }


@dataclass
class RuleSection:
    """规则分区"""
    section: str
    description: str
    rules: List[RuleDefinition] = field(default_factory=list)


@dataclass
class RuleWeights:
    """规则权重配置"""
    probability_weight: float = 1.0
    buffer_time_weight: float = 1.0
    priority_weight: float = 1.0
    status_weight: float = 0.5

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'RuleWeights':
        return cls(
            probability_weight=data.get('probability_weight', 1.0),
            buffer_time_weight=data.get('buffer_time_weight', 1.0),
            priority_weight=data.get('priority_weight', 1.0),
            status_weight=data.get('status_weight', 0.5),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            'probability_weight': self.probability_weight,
            'buffer_time_weight': self.buffer_time_weight,
            'priority_weight': self.priority_weight,
            'status_weight': self.status_weight,
        }


@dataclass
class HistoricalFeedback:
    """历史反馈记录"""
    enabled: bool = True
    feedback_file: str = "feedback/rule_feedback.json"
    min_samples_for_adjustment: int = 10


@dataclass
class RiskRulesConfig:
    """风险规则配置"""
    schema_version: str = "1.0"
    description: str = ""
    sections: List[RuleSection] = field(default_factory=list)
    conflict_resolution_strategy: str = "strictest"
    weights: RuleWeights = field(default_factory=RuleWeights)
    historical_feedback: HistoricalFeedback = field(default_factory=HistoricalFeedback)

    def get_all_rules(self) -> List[RuleDefinition]:
        """获取所有启用的规则"""
        rules = []
        for section in self.sections:
            rules.extend([r for r in section.rules if r.enabled])
        return rules

    def get_rules_by_section(self, section_name: str) -> List[RuleDefinition]:
        """获取指定分区的规则"""
        for section in self.sections:
            if section.section == section_name:
                return [r for r in section.rules if r.enabled]
        return []


class RiskRulesLoader:
    """规则加载器，支持热更新"""

    def __init__(self, config_path: Optional[str] = None):
        self.config_path = config_path
        self._config: Optional[RiskRulesConfig] = None
        self._last_load_time: float = 0
        self._rules_version: str = "1.0"
        if config_path:
            self.load(config_path)

    def load(self, config_path: str) -> bool:
        """从JSON文件加载规则"""
        path = Path(config_path)
        if not path.exists():
            logger.warning(f"风险规则配置文件不存在: {config_path}")
            return False

        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            self._parse_config(data)
            self.config_path = config_path
            self._last_load_time = time.time()
            logger.info(f"成功加载风险规则配置: {config_path}")
            return True
        except (json.JSONDecodeError, KeyError) as e:
            logger.error(f"风险规则配置解析错误: {e}")
            raise RiskRulesLoadError(f"规则配置解析失败: {e}")

    def _parse_config(self, data: Dict[str, Any]) -> None:
        """解析配置数据"""
        self._config = RiskRulesConfig(
            schema_version=data.get('rules_schema_version', '1.0'),
            description=data.get('description', ''),
            conflict_resolution_strategy=data.get('conflict_resolution', {}).get('strategy', 'strictest'),
        )

        # 解析规则分区
        for section_data in data.get('rule_sections', []):
            section = RuleSection(
                section=section_data['section'],
                description=section_data.get('description', ''),
            )
            for rule_data in section_data.get('rules', []):
                rule = RuleDefinition(
                    id=rule_data['id'],
                    condition=rule_data['condition'],
                    threshold=rule_data.get('threshold'),
                    boost=rule_data.get('boost'),
                    factor=rule_data.get('factor'),
                    risk_level=rule_data.get('risk_level'),
                    weight=rule_data.get('weight', 1.0),
                    enabled=rule_data.get('enabled', True),
                )
                section.rules.append(rule)
            self._config.sections.append(section)

        # 解析权重配置
        weights_data = data.get('weights', {})
        self._config.weights = RuleWeights.from_dict(weights_data)

        # 解析历史反馈配置
        feedback_data = data.get('historical_feedback', {})
        self._config.historical_feedback = HistoricalFeedback(
            enabled=feedback_data.get('enabled', True),
            feedback_file=feedback_data.get('feedback_file', 'feedback/rule_feedback.json'),
            min_samples_for_adjustment=feedback_data.get('min_samples_for_adjustment', 10),
        )

    def reload_if_modified(self) -> bool:
        """检查文件是否修改，若是则热更新"""
        if not self.config_path:
            return False

        path = Path(self.config_path)
        if not path.exists():
            return False

        mtime = path.stat().st_mtime
        if mtime > self._last_load_time:
            logger.info("检测到规则配置文件已修改，执行热更新")
            return self.load(self.config_path)
        return False

    def get_config(self) -> RiskRulesConfig:
        """获取当前配置"""
        if self._config is None:
            self._config = RiskRulesConfig()
        return self._config

    def validate_no_conflicts(self) -> List[Tuple[str, str]]:
        """
        检测规则冲突

        Returns:
            冲突规则对列表 [(rule_id_1, rule_id_2), ...]
        """
        if self._config is None:
            return []

        conflicts: List[Tuple[str, str]] = []
        all_rules = self._config.get_all_rules()

        # 按 condition 分组，检查同一 condition 是否有冲突的 risk_level
        condition_groups: Dict[str, List[RuleDefinition]] = {}
        for rule in all_rules:
            if rule.condition not in condition_groups:
                condition_groups[rule.condition] = []
            condition_groups[rule.condition].append(rule)

        # 检测同一 condition 不同 risk_level 的冲突
        for condition, rules in condition_groups.items():
            if len(rules) > 1:
                risk_levels = set(r.risk_level for r in rules if r.risk_level)
                if len(risk_levels) > 1:
                    # 同一条件多个风险等级，按策略解决
                    if self._config.conflict_resolution_strategy == "strictest":
                        # 严格模式：所有规则都会被保留，但在计算时会用最严格的
                        pass
                    else:
                        # 记录冲突但不处理（默认行为）
                        for i, r1 in enumerate(rules):
                            for r2 in rules[i + 1:]:
                                if r1.risk_level != r2.risk_level:
                                    conflicts.append((r1.id, r2.id))

        # 检测 threshold 冲突（相同 condition 相同 risk_level 但 threshold 不同）
        threshold_groups: Dict[str, Dict[str, List[RuleDefinition]]] = {}
        for rule in all_rules:
            if rule.threshold is not None and rule.risk_level:
                key = f"{rule.condition}:{rule.risk_level}"
                if key not in threshold_groups:
                    threshold_groups[key] = {}
                if rule.condition not in threshold_groups[key]:
                    threshold_groups[key][rule.condition] = []
                threshold_groups[key][rule.condition].append(rule)

        for key, groups in threshold_groups.items():
            for condition, rules in groups.items():
                if len(rules) > 1:
                    thresholds = set(str(r.threshold) for r in rules)
                    if len(thresholds) > 1:
                        # 阈值不同，记录为潜在冲突
                        logger.warning(f"检测到阈值冲突: condition={condition}, thresholds={[r.threshold for r in rules]}")

        return conflicts

    def get_conflict_resolved_rules(self) -> Dict[str, RuleDefinition]:
        """
        获取解决冲突后的规则映射

        使用 strictest 策略：同一 condition 保留最严格的规则
        """
        if self._config is None:
            return {}

        all_rules = self._config.get_all_rules()
        resolved: Dict[str, RuleDefinition] = {}

        # 按 condition 分组
        condition_groups: Dict[str, List[RuleDefinition]] = {}
        for rule in all_rules:
            if rule.condition not in condition_groups:
                condition_groups[rule.condition] = []
            condition_groups[rule.condition].append(rule)

        # 对每组应用冲突解决策略
        for condition, rules in condition_groups.items():
            if len(rules) == 1:
                resolved[rules[0].id] = rules[0]
            else:
                # strictest 策略：选择 risk_level 最严格的
                # high > medium > low
                level_priority = {'high': 0, 'medium': 1, 'low': 2}
                sorted_rules = sorted(
                    rules,
                    key=lambda r: level_priority.get(r.risk_level, 2) if r.risk_level else 2
                )
                for r in sorted_rules:
                    resolved[r.id] = r
                    logger.info(f"规则冲突解决: condition={condition}, 选择规则={r.id} (risk_level={r.risk_level})")

        return resolved


class FeedbackLogger:
    """简化版历史反馈记录器"""

    def __init__(self, feedback_file: str = "feedback/rule_feedback.json"):
        self.feedback_file = feedback_file
        self._records: List[Dict[str, Any]] = []
        self._load_existing()

    def _load_existing(self) -> None:
        """加载已有反馈记录"""
        path = Path(self.feedback_file)
        if path.exists():
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    self._records = json.load(f)
                logger.info(f"加载历史反馈记录: {len(self._records)} 条")
            except (json.JSONDecodeError, IOError) as e:
                logger.warning(f"无法加载历史反馈记录: {e}")
                self._records = []

    def record(
        self,
        package_id: str,
        surgery_id: str,
        predicted_risk_level: str,
        actual_risk_level: Optional[str],
        predicted_probability: float,
        actual_probability: Optional[float],
        deviation: float
    ) -> None:
        """
        记录预测结果与实际结果的偏差

        Args:
            package_id: 器械包ID
            surgery_id: 手术ID
            predicted_risk_level: 预测的风险等级
            actual_risk_level: 实际风险等级（如果有）
            predicted_probability: 预测的概率
            actual_probability: 实际概率（如果有）
            deviation: 偏差值（predicted - actual）
        """
        record = {
            'package_id': package_id,
            'surgery_id': surgery_id,
            'predicted_risk_level': predicted_risk_level,
            'actual_risk_level': actual_risk_level,
            'predicted_probability': predicted_probability,
            'actual_probability': actual_probability,
            'deviation': deviation,
            'timestamp': time.time(),
        }
        self._records.append(record)
        self._save()

    def _save(self) -> None:
        """保存反馈记录到文件"""
        path = Path(self.feedback_file)
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(self._records, f, indent=2, ensure_ascii=False)
        except IOError as e:
            logger.error(f"保存反馈记录失败: {e}")

    def analyze_deviation(self) -> Dict[str, Any]:
        """
        分析预测偏差

        Returns:
            偏差分析报告
        """
        if not self._records:
            return {
                'total_records': 0,
                'message': '暂无历史反馈数据'
            }

        # 统计有实际结果的记录
        records_with_actual = [r for r in self._records if r.get('actual_risk_level') is not None]
        if not records_with_actual:
            return {
                'total_records': len(self._records),
                'records_with_actual': 0,
                'message': '暂无包含实际结果的记录'
            }

        # 计算偏差统计
        deviations = [abs(r['deviation']) for r in records_with_actual if r.get('deviation') is not None]
        avg_deviation = sum(deviations) / len(deviations) if deviations else 0

        # 风险等级匹配率
        correct_predictions = sum(
            1 for r in records_with_actual
            if r.get('predicted_risk_level') == r.get('actual_risk_level')
        )
        accuracy = correct_predictions / len(records_with_actual) if records_with_actual else 0

        return {
            'total_records': len(self._records),
            'records_with_actual': len(records_with_actual),
            'average_deviation': round(avg_deviation, 4),
            'risk_level_accuracy': round(accuracy, 4),
            'correct_predictions': correct_predictions,
        }

    def suggest_threshold_adjustment(self) -> Dict[str, Any]:
        """
        基于历史反馈生成阈值调整建议

        Returns:
            调整建议
        """
        analysis = self.analyze_deviation()
        if analysis.get('records_with_actual', 0) < 10:
            return {
                'suggestion': 'insufficient_data',
                'message': f'样本不足，需要至少10条记录，当前只有{analysis.get("records_with_actual", 0)}条'
            }

        avg_deviation = analysis.get('average_deviation', 0)
        accuracy = analysis.get('risk_level_accuracy', 0)

        suggestions = []
        if avg_deviation > 0.2:
            suggestions.append({
                'type': 'probability_threshold',
                'direction': 'increase' if avg_deviation > 0 else 'decrease',
                'reason': f'平均偏差较大({avg_deviation:.2f})，建议调整概率阈值'
            })

        if accuracy < 0.7:
            suggestions.append({
                'type': 'risk_level_threshold',
                'direction': 'adjust',
                'reason': f'风险等级准确率较低({accuracy:.2%})，建议重新评估阈值'
            })

        return {
            'suggestion': 'adjust' if suggestions else 'maintain',
            'analysis': analysis,
            'adjustments': suggestions,
        }


def create_rules_loader(config_path: Optional[str] = None) -> RiskRulesLoader:
    """创建规则加载器的便捷函数"""
    return RiskRulesLoader(config_path)


def create_feedback_logger(feedback_file: str = "feedback/rule_feedback.json") -> FeedbackLogger:
    """创建反馈记录器的便捷函数"""
    return FeedbackLogger(feedback_file)