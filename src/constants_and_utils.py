"""
> constants.py

This file contains constants and utilities (e.g., general functions) used throughout the project.
"""

from pathlib import Path
import yaml
import shutil
import os
import errno

# Note that all paths are relative to the base folder of the repository
# Thanks to the use of the Path library, we can use both forward and backward slashes in the paths (i.e., they are cross-platform)
DATASET_EXTENSION = '.yaml'

MODEL_NAME = 'model.yaml' # Name of the file used for storying the model (in YAML format) inside each experiment subfolder
LEARNED_DOMAIN_NAME = 'learned_domain.pddl' # Name of the file used for storing the propositional domain learned by the transformer (in PDDL format) inside each experiment subfolder

PLANNING_FOLDER_NAME = 'planning' # Name of the subfolder inside each experiment folder where planning results (and state mapping) are stored
MAPPING_FILE_NAME = 'mapping.pkl' # Name of the file inside PLANNING_FOLDER where the state mapping is stored
PLANNING_RESULTS_FILE_NAME = 'results.json' # Name of the file inside PLANNING_FOLDER where the summary of planning results is stored

# --- YAML format ---

# Dummy class for representing lists in YAML format like [...] instead of the default - ... format
class FlowStyleList(list):
    pass

def flow_style_list_representer(dumper, data):
    return dumper.represent_sequence('tag:yaml.org,2002:seq', data, flow_style=True)

yaml.add_representer(FlowStyleList, flow_style_list_representer)

# --- Functions ---
# We also include functions that are used throughout the codebase

def remove_if_exists(path : Path):
    """
    Removes the folder or file given by the path if it exists. Otherwise, does nothing.
    """
    # File
    if os.path.isfile(path) or os.path.islink(path):
        try:
            os.remove(path)
        except OSError as e:
            if e.errno != errno.ENOENT: # errno.ENOENT = no such file or directory
                raise # re-raise exception if a different error occurred
    # Folder
    elif os.path.isdir(path):
        shutil.rmtree(path) # Remove folder and contents