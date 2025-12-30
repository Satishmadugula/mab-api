import numpy as np
from typing import List, Dict, Any, Optional
from abc import ABC, abstractmethod
from logging import getLogger
import json
from datetime import datetime

logger = getLogger(__name__)

class AbstractBandit(ABC):
    """Abstract base class for bandit algorithms"""
    @abstractmethod
    def select_arm(self, context: np.ndarray) -> int:
        pass

    @abstractmethod
    def update(self, arm: int, context: np.ndarray, reward: float) -> None:
        pass

class ExplainableLinUCB(AbstractBandit):
    """Linear Upper Confidence Bound implementation with explainability features"""

    def __init__(self, n_arms: int, n_features: int, alpha: float = 1.0, feature_names: Optional[List[str]] = None):
        logger.debug(f"Initializing ExplainableLinUCB with n_arms={n_arms}, n_features={n_features}, alpha={alpha}")
        self.n_arms = n_arms
        self.n_features = n_features
        self.alpha = alpha
        self.total_pulls = 0
        self.cumulative_reward = 0.0
        self.arm_pulls = {}
        self.rewards_history = []

        # NEW: Explainability features
        self.feature_names = feature_names or [f"feature_{i}" for i in range(n_features)]
        self.decision_log = []  # Store decision explanations
        self.arm_names = [f"arm_{i}" for i in range(n_arms)]  # Will be updated with actual PG names
        self.theta_history = []  # Track theta evolution over time
        self.confidence_history = []  # Track confidence bounds

        self._initialize_parameters()
        self.rng = np.random.default_rng(seed=42)

    def set_arm_names(self, arm_names: List[str]) -> None:
        """Set meaningful names for arms (e.g., PG names)"""
        if len(arm_names) == self.n_arms:
            self.arm_names = arm_names
            logger.debug(f"Updated arm names: {self.arm_names}")

    def _initialize_parameters(self) -> None:
        logger.debug("Initializing A matrices and b vectors")
        self.A: List[np.ndarray] = [
            np.identity(self.n_features) for _ in range(self.n_arms)
        ]
        self.b: List[np.ndarray] = [
            np.zeros((self.n_features, 1)) for _ in range(self.n_arms)
        ]
        logger.debug(f"A matrices initialized: {[a.shape for a in self.A]}")
        logger.debug(f"b vectors initialized: {[b.shape for b in self.b]}")

    def _compute_ucb_with_explanation(self, context: np.ndarray, arm: int) -> Dict[str, Any]:
        """Compute UCB with detailed explanation data"""
        logger.debug(f"Computing UCB with explanation for arm={arm}")
        try:
            a_inv = np.linalg.inv(self.A[arm])
            theta = a_inv @ self.b[arm]
            theta_flat = theta.flatten()

            mean_estimate = float(theta.T @ context)
            exploration_bonus = self.alpha * float(np.sqrt(context.T @ a_inv @ context))
            ucb_score = mean_estimate + exploration_bonus

            # NEW: Feature contributions for explainability
            context_flat = context.flatten()
            feature_contributions = theta_flat * context_flat

            explanation = {
                'arm': arm,
                'arm_name': self.arm_names[arm],
                'theta_weights': theta_flat.tolist(),
                'mean_estimate': mean_estimate,
                'exploration_bonus': exploration_bonus,
                'ucb_score': ucb_score,
                'feature_contributions': feature_contributions.tolist(),
                'context_values': context_flat.tolist(),
                'confidence_width': exploration_bonus / self.alpha if self.alpha > 0 else 0,
                'pulls_count': self.arm_pulls.get(arm, 0)
            }

            logger.debug(f"UCB explanation for arm {arm}: {explanation}")
            return explanation

        except np.linalg.LinAlgError as e:
            logger.warning(f"LinAlgError when computing UCB for arm {arm}: {e}")
            return {
                'arm': arm,
                'arm_name': self.arm_names[arm],
                'ucb_score': float('-inf'),
                'error': str(e)
            }
        except Exception as e:
            logger.exception(f"Unexpected error in _compute_ucb_with_explanation for arm {arm}: {e}")
            return {
                'arm': arm,
                'arm_name': self.arm_names[arm],
                'ucb_score': float('-inf'),
                'error': str(e)
            }

    def _compute_ucb(self, context: np.ndarray, arm: int) -> float:
        """Original UCB computation for backward compatibility"""
        explanation = self._compute_ucb_with_explanation(context, arm)
        return explanation.get('ucb_score', float('-inf'))

    def select_arm_with_explanation(self, context: np.ndarray, allowed_arms=None) -> Dict[str, Any]:
        """Select arm with full explainability data"""
        logger.debug("Selecting arm with explanation")

        try:
            self.total_pulls += 1
            context = np.asarray(context).reshape(-1, 1)
            logger.debug(f"Context reshaped to: {context.T}")
        except Exception as e:
            logger.exception(f"Error reshaping context in select_arm_with_explanation: {e}")
            chosen = self.rng.integers(0, self.n_arms)
            return {
                'chosen_arm': chosen,
                'chosen_arm_name': self.arm_names[chosen],
                'decision_type': 'error_fallback',
                'error': str(e)
            }

        if allowed_arms is None:
            arms_to_consider = list(range(self.n_arms))
        else:
            arms_to_consider = list(allowed_arms)

        # Exploration phase
        if self.total_pulls <= len(arms_to_consider) * 3:
            chosen_arm = self.rng.choice(list(arms_to_consider))
            explanation = {
                'chosen_arm': chosen_arm,
                'chosen_arm_name': self.arm_names[chosen_arm],
                'decision_type': 'random_exploration',
                'total_pulls': self.total_pulls,
                'exploration_threshold': len(arms_to_consider) * 3,
                'context_features': dict(zip(self.feature_names, context.flatten().tolist())),
                'timestamp': datetime.now().isoformat()
            }

            self.arm_pulls[chosen_arm] = self.arm_pulls.get(chosen_arm, 0) + 1
            self.decision_log.append(explanation)
            return explanation

        try:
            # UCB-based selection with explanations
            arm_explanations = [
                self._compute_ucb_with_explanation(context, arm) 
                for arm in arms_to_consider
            ]

            # Find the best arm
            valid_explanations = [exp for exp in arm_explanations if exp.get('ucb_score') != float('-inf')]
            if not valid_explanations:
                # Fallback to random
                chosen_arm = self.rng.choice(arms_to_consider)
                explanation = {
                    'chosen_arm': chosen_arm,
                    'chosen_arm_name': self.arm_names[chosen_arm],
                    'decision_type': 'fallback_random',
                    'error': 'All UCB scores invalid'
                }
            else:
                best_explanation = max(valid_explanations, key=lambda x: x['ucb_score'])
                chosen_arm = best_explanation['arm']

                # NEW: Create comprehensive explanation
                explanation = {
                    'chosen_arm': chosen_arm,
                    'chosen_arm_name': self.arm_names[chosen_arm],
                    'decision_type': 'ucb_based',
                    'chosen_arm_details': best_explanation,
                    'all_arms_comparison': arm_explanations,
                    'context_features': dict(zip(self.feature_names, context.flatten().tolist())),
                    'feature_importance_ranking': self._get_feature_importance_ranking(chosen_arm),
                    'top_contributing_features': self._get_top_contributing_features(best_explanation),
                    'decision_confidence': self._calculate_decision_confidence(arm_explanations),
                    'total_pulls': self.total_pulls,
                    'timestamp': datetime.now().isoformat()
                }

        except Exception as e:
            logger.exception(f"Error computing UCB scores: {e}")
            chosen_arm = self.rng.choice(arms_to_consider)
            explanation = {
                'chosen_arm': chosen_arm,
                'chosen_arm_name': self.arm_names[chosen_arm],
                'decision_type': 'error_fallback',
                'error': str(e)
            }

        # Update metrics and log decision
        try:
            self.arm_pulls[chosen_arm] = self.arm_pulls.get(chosen_arm, 0) + 1
            self.decision_log.append(explanation)

            # Keep only recent decisions (last 1000)
            if len(self.decision_log) > 1000:
                self.decision_log = self.decision_log[-1000:]

        except Exception as e:
            logger.exception(f"Error updating metrics: {e}")

        return explanation

    def select_arm(self, context: np.ndarray, allowed_arms=None) -> int:
        """Original select_arm method for backward compatibility"""
        explanation = self.select_arm_with_explanation(context, allowed_arms)
        return explanation['chosen_arm']

    def _get_feature_importance_ranking(self, arm: int) -> List[Dict[str, Any]]:
        """Get feature importance ranking for a specific arm"""
        try:
            a_inv = np.linalg.inv(self.A[arm])
            theta = (a_inv @ self.b[arm]).flatten()

            importance_data = [
                {
                    'feature_name': self.feature_names[i],
                    'weight': float(theta[i]),
                    'absolute_importance': float(abs(theta[i]))
                }
                for i in range(len(theta))
            ]

            # Sort by absolute importance
            importance_data.sort(key=lambda x: x['absolute_importance'], reverse=True)
            return importance_data

        except Exception as e:
            logger.exception(f"Error computing feature importance: {e}")
            return []

    def _get_top_contributing_features(self, arm_explanation: Dict[str, Any], top_k: int = 3) -> List[Dict[str, Any]]:
        """Get top contributing features for the current decision"""
        try:
            if 'feature_contributions' not in arm_explanation:
                return []

            contributions = arm_explanation['feature_contributions']
            context_values = arm_explanation['context_values']

            feature_data = [
                {
                    'feature_name': self.feature_names[i],
                    'contribution': float(contributions[i]),
                    'context_value': float(context_values[i]),
                    'weight': float(arm_explanation['theta_weights'][i])
                }
                for i in range(len(contributions))
            ]

            # Sort by absolute contribution
            feature_data.sort(key=lambda x: abs(x['contribution']), reverse=True)
            return feature_data[:top_k]

        except Exception as e:
            logger.exception(f"Error computing top contributing features: {e}")
            return []

    def _calculate_decision_confidence(self, arm_explanations: List[Dict[str, Any]]) -> float:
        """Calculate confidence in the decision based on UCB score differences"""
        try:
            valid_scores = [exp['ucb_score'] for exp in arm_explanations if exp.get('ucb_score') != float('-inf')]
            if len(valid_scores) < 2:
                return 1.0

            valid_scores.sort(reverse=True)
            best_score = valid_scores[0]
            second_best = valid_scores[1]

            # Confidence based on margin between best and second best
            if best_score == second_best:
                return 0.5

            confidence = (best_score - second_best) / max(abs(best_score), abs(second_best), 1e-10)
            return min(max(confidence, 0.0), 1.0)

        except Exception as e:
            logger.exception(f"Error calculating decision confidence: {e}")
            return 0.5

    def update(self, arm: int, context: np.ndarray, reward: float) -> None:
        """Update with theta tracking for explainability"""
        print(f"Total pulls: {self.total_pulls}")
        logger.debug(f"Updating model for arm {arm} with reward {reward}")

        # Store theta before update for comparison
        try:
            old_theta = (np.linalg.inv(self.A[arm]) @ self.b[arm]).flatten()
        except:
            old_theta = np.zeros(self.n_features)

        try:
            context = np.asarray(context).reshape(-1, 1)
            logger.debug(f"Context reshaped to: {context.T}")
        except Exception as e:
            logger.exception(f"Error reshaping context in update: {e}")
            return

        try:
            self.A[arm] += context @ context.T
            self.b[arm] += reward * context

            # NEW: Track theta evolution
            try:
                new_theta = (np.linalg.inv(self.A[arm]) @ self.b[arm]).flatten()
                theta_change = new_theta - old_theta

                theta_update_info = {
                    'arm': arm,
                    'arm_name': self.arm_names[arm],
                    'old_theta': old_theta.tolist(),
                    'new_theta': new_theta.tolist(),
                    'theta_change': theta_change.tolist(),
                    'reward': reward,
                    'context': context.flatten().tolist(),
                    'timestamp': datetime.now().isoformat(),
                    'total_pulls': self.total_pulls
                }

                self.theta_history.append(theta_update_info)

                # Keep only recent updates (last 500)
                if len(self.theta_history) > 500:
                    self.theta_history = self.theta_history[-500:]

            except Exception as e:
                logger.exception(f"Error tracking theta evolution: {e}")

        except Exception as e:
            logger.exception(f"Error updating model parameters for arm {arm}: {e}")
            return

        try:
            self.cumulative_reward += reward
            self.rewards_history.append(reward)
            logger.debug(f"Updated cumulative reward: {self.cumulative_reward}")
        except Exception as e:
            logger.exception(f"Error updating metrics in update: {e}")

    def get_global_feature_importance(self) -> Dict[str, Any]:
        """Get global feature importance across all arms"""
        try:
            global_importance = {}

            for i, feature_name in enumerate(self.feature_names):
                feature_weights = []
                for arm in range(self.n_arms):
                    try:
                        theta = (np.linalg.inv(self.A[arm]) @ self.b[arm]).flatten()
                        feature_weights.append(abs(theta[i]))
                    except:
                        continue

                if feature_weights:
                    global_importance[feature_name] = {
                        'mean_absolute_weight': float(np.mean(feature_weights)),
                        'max_absolute_weight': float(np.max(feature_weights)),
                        'std_weight': float(np.std(feature_weights)),
                        'arms_using_feature': len(feature_weights)
                    }

            # Sort by mean absolute weight
            sorted_features = sorted(
                global_importance.items(),
                key=lambda x: x[1]['mean_absolute_weight'],
                reverse=True
            )

            return {
                'feature_importance': dict(sorted_features),
                'most_important_feature': sorted_features[0][0] if sorted_features else None,
                'timestamp': datetime.now().isoformat()
            }

        except Exception as e:
            logger.exception(f"Error computing global feature importance: {e}")
            return {}

    def get_arm_summary(self) -> List[Dict[str, Any]]:
        """Get summary statistics for each arm"""
        try:
            arm_summaries = []

            for arm in range(self.n_arms):
                try:
                    theta = (np.linalg.inv(self.A[arm]) @ self.b[arm]).flatten()
                    arm_rewards = [h['reward'] for h in self.theta_history if h['arm'] == arm]

                    summary = {
                        'arm': arm,
                        'arm_name': self.arm_names[arm],
                        'pulls_count': self.arm_pulls.get(arm, 0),
                        'current_theta': theta.tolist(),
                        'theta_magnitude': float(np.linalg.norm(theta)),
                        'average_reward': float(np.mean(arm_rewards)) if arm_rewards else 0.0,
                        'recent_rewards': arm_rewards[-10:] if arm_rewards else [],
                        'feature_weights': dict(zip(self.feature_names, theta.tolist()))
                    }
                    arm_summaries.append(summary)

                except Exception as e:
                    logger.exception(f"Error computing summary for arm {arm}: {e}")
                    continue

            return arm_summaries

        except Exception as e:
            logger.exception(f"Error computing arm summaries: {e}")
            return []

    def export_explanations(self, filepath: str) -> bool:
        """Export all explanation data to a JSON file"""
        try:
            export_data = {
                'model_info': {
                    'n_arms': self.n_arms,
                    'n_features': self.n_features,
                    'alpha': self.alpha,
                    'total_pulls': self.total_pulls,
                    'feature_names': self.feature_names,
                    'arm_names': self.arm_names,
                    'export_timestamp': datetime.now().isoformat()
                },
                'decision_log': self.decision_log,
                'theta_history': self.theta_history,
                'global_feature_importance': self.get_global_feature_importance(),
                'arm_summaries': self.get_arm_summary()
            }

            with open(filepath, 'w') as f:
                json.dump(export_data, f, indent=2)

            logger.info(f"Explanations exported to {filepath}")
            return True

        except Exception as e:
            logger.exception(f"Error exporting explanations: {e}")
            return False

    @property
    def average_reward(self) -> float:
        try:
            avg_reward = (self.cumulative_reward / self.total_pulls 
            if self.total_pulls > 0 else 0.0)
            logger.debug(f"Computed average reward: {avg_reward}")
            return avg_reward
        except Exception as e:
            logger.exception(f"Error computing average_reward: {e}")
            return 0.0

# Backward compatibility alias
LinUCB = ExplainableLinUCB
