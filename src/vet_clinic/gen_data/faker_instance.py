"""The shared Faker instance for the generator.

Every random choice goes through this one seeded instance, so a run is
reproducible. The seed is "PawsWell" unless the FAKER_SEED environment variable
is set.
"""

import os

from faker import Faker

fake = Faker()
fake.seed_instance(os.environ.get("FAKER_SEED", "PawsWell"))
