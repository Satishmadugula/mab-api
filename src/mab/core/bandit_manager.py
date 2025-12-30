import os
import pickle
import glob
from logging_config import logger
from modules.services.linucb_explainable import ExplainableLinUCB
# from modules.utils.utilities import initialize_pg_encoder
from core.config import (
    BANDIT_FEATURE_NAMES,
    BANDIT_N_FEATURES,
    BANDIT_ALPHA,
)


class BanditManager:
    """
    Generic bandit manager for any payment method.
    Example usage:
        upi_bandit = BanditManager("UPI")
        card_bandit = BanditManager("CARD")
    """

    def __init__(self, method: str):
        self.method = method.upper()
        self.dir = f"bandit_versions/{self.method.lower()}"
        os.makedirs(self.dir, exist_ok=True)
        self.version = 0
        self.active_pgs = []
        self.bandit = None
        # Context and feature names
        self.feature_names = BANDIT_FEATURE_NAMES
        self.n_features = BANDIT_N_FEATURES
        self.load_bandits_from_disk()  # Load existing bandit or create new

    
    # Load the latest bandit
    def load_bandits_from_disk(self):
        filename_pattern = f"{self.dir}/{self.method.lower()}_bandit_v*.pkl"
        files = glob.glob(filename_pattern)

        if not files:
            logger.info(f"No {self.method} bandit found → creating a new one...")
            self.reset_bandit(self.active_pgs)  # initialize new version
            return
        
        versions = [
            int(os.path.basename(f).split("v")[1].split(".")[0])
            for f in files
        ]
        self.version = max(versions)

        # loads the bandit as it contains ExplainableLinUCB instance and active pgs
        with open(f"{self.dir}/{self.method.lower()}_bandit_v{self.version}.pkl", "rb") as f:
            data = pickle.load(f)

        self.bandit = data["bandit"]
        self.active_pgs = data["pgs"]
        logger.info(
            f"Loaded {self.method} Bandit v{self.version} with PGs: {self.active_pgs}"
        )

        # reset if schema or config mismatches
        if (
            self.bandit.n_features != self.n_features
            or self.bandit.feature_names != self.feature_names
            or self.bandit.alpha != BANDIT_ALPHA
        ):
            logger.warning(
                f"{self.method} bandit schema mismatch → resetting"
            )
            self.reset_bandit(self.active_pgs)


    # Save bandit to disk
    def save_bandit(self):
        filepath = f"{self.dir}/{self.method.lower()}_bandit_v{self.version}.pkl"

        with open(filepath, "wb") as f:
            pickle.dump({"bandit": self.bandit, "pgs": self.active_pgs}, f)

        logger.info(f"Saved {self.method} Bandit v{self.version} to {filepath}")

    
    # # Reset bandit whenever PG list changes
    # def reset_bandit(self):
    #     pg_map = initialize_pg_encoder()
    #     new_pgs = pg_map.get(self.method.lower(), [])

    #     # Reset bandit (PG change OR schema change)
    #     needs_reset = (
    #         self.bandit is None
    #         or new_pgs != self.active_pgs
    #         or self.bandit.n_features != self.n_features
    #         or self.bandit.feature_names != self.feature_names
    #         or self.bandit.alpha != BANDIT_ALPHA
    #     )
    #     if not needs_reset:
    #         return False
        

    #     logger.info(
    #     f"{self.method} Bandit reset triggered | "
    #     f"pg_change={new_pgs != self.active_pgs}, "
    #     f"feature_mismatch={self.bandit and self.bandit.n_features != self.n_features}, "
    #     f"feature_name_mismatch={self.bandit and self.bandit.feature_names != self.feature_names}, "
    #     f"alpha_mismatch={self.bandit and self.bandit.alpha != BANDIT_ALPHA}"
    #     )

    #     self.version += 1
    #     self.active_pgs = new_pgs

    #     # Initialize new bandit model
    #     self.bandit = ExplainableLinUCB(
    #         n_arms=len(new_pgs),
    #         n_features=self.n_features,
    #         alpha=BANDIT_ALPHA,
    #         feature_names=self.feature_names,
    #     )
    #     self.bandit.set_arm_names(new_pgs)

    #     self.save_bandit()
    #     return True

    def reset_bandit(self, new_pgs: list[str]):
        needs_reset = (
            self.bandit is None
            or new_pgs != self.active_pgs
            or self.bandit.n_features != self.n_features
            or self.bandit.feature_names != self.feature_names
            or self.bandit.alpha != BANDIT_ALPHA
        )

        if not needs_reset:
            return False

        logger.info(
            f"{self.method} Bandit reset | "
            f"pg_change={new_pgs != self.active_pgs}"
        )

        self.version += 1
        self.active_pgs = new_pgs

        self.bandit = ExplainableLinUCB(
            n_arms=len(new_pgs),
            n_features=self.n_features,
            alpha=BANDIT_ALPHA,
            feature_names=self.feature_names,
        )
        self.bandit.set_arm_names(new_pgs)

        self.save_bandit()
        return True

upi_bandit = BanditManager("UPI")
card_bandit = BanditManager("CARD")