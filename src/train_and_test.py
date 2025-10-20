"""
> train_and_test.py
Run as: python -m src.train_and_test
Example for training and testing:
    python -m src.train_and_test --train-mode supersede --test-mode supersede --train-dataset train_0 --test-dataset test_0 --num-predicates 3 --weight-init-method c --train-steps 1000 --batch-size 16 --verbose

Main entry point/script for the project. It contains the functionality needed to train and test the model on a dataset.
"""

import argparse
from pathlib import Path
import os
from os.path import dirname, abspath
import yaml
from torch.utils.data import DataLoader, WeightedRandomSampler
from lightning.pytorch import Trainer, seed_everything
from lightning.pytorch.loggers import TensorBoardLogger


#import logging
#logging.getLogger("lightning.pytorch").setLevel(logging.ERROR) # Make Lightning less verbose

from colorama import init, Fore, Style # For colored output in the terminal
init(autoreset=True)

from src.constants_and_utils import *
from src.data_utils import CommonDataset, collate_fn
from src.propositional_transformer import LitPropositionalTransformer

def color_bool(val:bool) -> str:
    """
    Shortcut for printing boolean values in color: True in green, False in red.
    """
    return f"{Fore.GREEN}{val}{Style.RESET_ALL}" if val else f"{Fore.RED}{val}{Style.RESET_ALL}"

def parse_args():
    """
    Parses command line arguments.
    """
    parser = argparse.ArgumentParser(description="Script for training and testing the model.")
    
    # We use the parameter --name to test the ground truth models (i.e., those where weights are set by hand from the ground truth domain)
    parser.add_argument('--name', type=str, default=None, 
                        help=('If this argument is used, we will not use the default experiment ID, but the provided name instead.'
                              'This is useful for debugging or running specific experiments.'))
    parser.add_argument('--datasets-dir', type=Path, default='data/datasets', help='Path to the datasets directory.')
    parser.add_argument('--experiments-dir', type=Path, default='experiments', help='Path to the experiments directory.')
    parser.add_argument('--train-mode', choices=('skip', 'missing', 'supersede'), default='skip',
                        help=('What to do in the training phase:'
                              ' > skip: do not train and jump right to testing'
                              ' > missing: train the model unless it already exists (i.e., the subfolder in experiments already exists)'
                              ' > supersede: train the model and overwrite it if it already exists'))
    parser.add_argument('--test-mode', choices=('skip', 'missing', 'supersede'), default='skip',
                        help=('What to do in the testing phase:'
                              ' > skip: do not test'
                              ' > missing: test the model unless it had already been tested (i.e., the test subfolder already exists)'
                              ' > supersede: test the model while overwriting previous results, if any'
                              'NOTE: we always test on the training dataset, regardless of this argument.'))
    parser.add_argument('--train-dataset', type=str, required=True, 
                        help= 'Name of the training dataset inside the data/datasets folder. Just provide the name, without the YAML extension, e.g., "train_0".') 
    parser.add_argument('--test-dataset', type=str, default=None,
                        help='Name of the test dataset inside the data/datasets folder. Just provide the name, without the YAML extension, e.g., "test_0".')  
    parser.add_argument('--seed', type=int, default=1, help='Random seed for reproducibility.')
    parser.add_argument('--verbose', action='store_true', default=False,
                        help='Enable verbose output.')
    parser.add_argument('--num-predicates', type=int, default=5, help='Number of predicates/attention heads of the model.')
    parser.add_argument('--weight-init-method', choices=('u', 'c'), default='u',
                        help="Method for initializing the model weights: all constant to 0.5 ('c'), or uniformly from [0,1) ('u').")
    parser.add_argument('--train-steps', type=int, default=5000, help='Number of training steps over the whole dataset (the number of epochs will also depend on the dataset size and batch size).')
    parser.add_argument('--lr', type=float, default=0.02, help='Learning rate for the optimizer.')
    parser.add_argument('--batch-size', type=int, default=-1, help='Batch size for training. Use -1 to use the whole dataset as a single batch (i.e., no SGD).')
    parser.add_argument('--gamma', type=float, default=0, help='Weight for the entropy loss used for regularization. It is linearly annealed from gamma to -gamma over the training epochs.')
    parser.add_argument('--weight-clip', type=float, default=0, help='Value for clipping weights (q,k,v values) to improve training stability. Weights are clipped to [0+eps,1-eps].')
    parser.add_argument('--grad-clip', type=float, default=0, help='Gradient clipping value to prevent exploding gradients. By default, we do not do gradient clipping (i.e., default value is 0).')
    parser.add_argument('--bce-weight', type=float, default=0.5, help=('Weight for the negative samples (i.e., invalid actions with label=1) when calculating the weighted BCE loss. Must be between 0 and 1.'
                                                                       'If set to 0.5, it means that we treat positive and negative samples equally.'))
    parser.add_argument('--focal-coeff', type=float, default=0, help='Focal loss coefficient. If > 0, we use focal loss instead of BCE loss. By default, we do not use focal loss (i.e., default value is 0).')
    parser.add_argument('--log-every-n-steps', type=int, default=50, help='Logging period for Tensorboard (in training steps). Use 0 to disable logging.')
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cpu', help='Device to use for training and evaluation.')

    args = parser.parse_args()
    return args

def validate_and_modify_args(args):
    """
    Makes sure the arguments are correct and modifies them if necessary.
    """
    if args.test_dataset is None and args.test_mode != 'skip':
        raise ValueError("test_dataset is not specified. Please provide a test dataset.")
    if args.train_mode == args.test_mode == 'skip':
        raise ValueError("Both train_mode and test_mode cannot be 'skip'. Please specify at least one mode to run.")
    if args.train_mode != 'skip' and args.train_dataset is None:
        raise ValueError("train_mode is not 'skip', but train_dataset is not specified. Please provide a training dataset.")
    if args.test_mode != 'skip' and args.test_dataset is None:
        raise ValueError("test_mode is not 'skip', but test_dataset is not specified. Please provide a test dataset.")
    if args.num_predicates <= 0:
        raise ValueError("num_predicates must be a positive integer.")
    if args.train_steps < 0:
        raise ValueError("train_steps must be a positive integer.")
    if args.lr <= 0:
        raise ValueError("lr (learning rate) must be a positive float.")
    if args.batch_size <= 0 and args.batch_size != -1:
        raise ValueError("batch_size must be either a positive integer or -1.")
    if args.weight_clip < 0:
        raise ValueError("weight_clip must be a non-negative float.")
    if args.grad_clip < 0:
        raise ValueError("grad_clip must be a positive float if specified.")
    if args.bce_weight <= 0 or args.bce_weight >= 1:
        raise ValueError("bce_weight must be a float between 0 and 1 (exclusive).")
    if args.focal_coeff < 0:
        raise ValueError("focal_coeff must be a non-negative float.")
    if args.log_every_n_steps < 0:
        raise ValueError("log_every_n_steps must be a non-negative integer.")

    # Modify the args to include the full paths to the datasets
    if args.train_dataset is not None:
        if any(c in args.train_dataset for c in {'/', '\\', '.'}):
            raise ValueError("train_dataset must not contain slashes ('/' or '\\') or dots. Just provide the name, without the YAML extension, e.g., 'train_0'.")       
        args.train_dataset = args.datasets_dir / (args.train_dataset + DATASET_EXTENSION)
        if not args.train_dataset.is_file():
            raise FileNotFoundError(f"Train dataset file {args.train_dataset} does not exist. Please provide a valid dataset file.")

    if args.test_dataset is not None:
        if any(c in args.test_dataset for c in {'/', '\\', '.'}):
            raise ValueError("test_dataset must not contain slashes ('/' or '\\') or dots. Just provide the name, without the YAML extension, e.g., 'test_0'.") 
        args.test_dataset = args.datasets_dir / (args.test_dataset + DATASET_EXTENSION)
        if not args.test_dataset.is_file():
            raise FileNotFoundError(f"Test dataset file {args.test_dataset} does not exist. Please provide a valid dataset file.")

def get_experiment_id(args):
    """
    Obtain a unique identifier for the current experiment, based on the command line arguments.F
    This ID only depends on the training arguments, which are the one that influence the trained model (i.e., learned model weights).
    However, it does not depend on the test arguments. This allows testing the same model using different test datasets and arguments.
    """
    id = f"{args.train_dataset.stem}_p={args.num_predicates}_i={args.weight_init_method}_lr={args.lr:.1e}_b={args.batch_size}_g={args.gamma}_wc={args.weight_clip}_gc={args.grad_clip}_bce={args.bce_weight}-{args.focal_coeff}_its={args.train_steps}_s={args.seed}"
    return id

def train(args, experiment_folder, model_path, learned_domain_path):
    """
    Trains the model on the dataset.
    """
    # If args.train_mode is 'supersede', we remove the model file if it exists, so that we can retrain the model
    if args.train_mode == 'supersede':  
        remove_if_exists(experiment_folder) # We remove the whole folder, since the test results are no longer valid

    # If the model exists at this point, we know that args.train_mode is 'missing', so we skip training
    if not model_path.exists():
        # Load the training dataset
        train_dataset = CommonDataset(args.train_dataset)
        num_actions = train_dataset.num_actions # The number of actions used by the model is determined by the training dataset 
        print("> Loaded training dataset from", args.train_dataset)

        # Initialize the model
        model = LitPropositionalTransformer(args.num_predicates, num_actions, args.weight_init_method, args.lr, args.gamma, args.weight_clip, args.bce_weight,
                                            args.focal_coeff, args.log_every_n_steps, verbose=False) # We don't use verbose True as too much is printed
        print(f"> Initialized model with {model.num_actions} actions and {model.num_predicates} predicates.")

        # Logger
        logger = TensorBoardLogger(save_dir=experiment_folder, name="logs", version="") if args.log_every_n_steps > 0 else None

        # Data functionality
        batch_size = args.batch_size if args.batch_size > 0 else len(train_dataset) # If batch size is -1, we use the whole dataset as a single batch
        train_dataloader = DataLoader(train_dataset, batch_size=batch_size, shuffle=True, collate_fn=collate_fn)
           
        # Trainer
        trainer = Trainer(
            accelerator = 'gpu' if args.device == 'cuda' else 'cpu',
            devices              = 1,
            logger               = logger,
            enable_checkpointing = False,
            max_steps            = args.train_steps,
            gradient_clip_val    = args.grad_clip if args.grad_clip > 0 else None,
            gradient_clip_algorithm="norm"
        )
        
        print("> Starting training.")
        trainer.fit(model, train_dataloader)
        print("> Training completed.")

        # Save the model weights to a YAML file in the experiments folder
        model_path.parent.mkdir(parents=True, exist_ok=True) # Create the experiment folder
        model.save_weights_to_yaml(model_path)
        print(f"> Model weights saved to {model_path}.")

        # Also save the (quantized) model weights as the PDDL domain they encode
        model.save_weights_as_pddl(learned_domain_path, train_dataset.actions)

def save_and_print_test_results(pred_output, test_results_path, verbose):
    """
    We save the results to YAML and also print them to the console if verbose is True.
    """
    # We ensure YAML output is human readable
    # We use FlowStyleList so that lists are output like [...] instead of - ...
    predictions_yaml = [FlowStyleList(p) for p in pred_output['predictions']] 
    traces_yaml = [FlowStyleList(t) for t in pred_output['traces']]
    yaml_dict = {'accuracy': pred_output['accuracy'],
                  'correct': pred_output['correct'],
                  'labels': pred_output['labels'],
                  'traces': traces_yaml,
                  'predictions': predictions_yaml} 

    # Save the test results to a YAML file
    with open(test_results_path, 'w') as file:
        yaml.dump(yaml_dict, file, default_flow_style=False, sort_keys=False)

    # Print the test results if verbose is enabled
    if verbose:    
        accuracy = pred_output['accuracy']
        traces, labels, predictions, correct = pred_output['traces'], pred_output['labels'], pred_output['predictions'], pred_output['correct']
        print(">>> Test results:")
        print(f">> Accuracy: {accuracy:.2f}")
        print(f">> Trace predictions:\n")
        for t, l, p, c in zip(traces, labels, predictions, correct):
            print(f"> Trace: {t}, Label: {l}, Prediction: {p}, Correct: {color_bool(c)}")


def test(args, experiment_folder, model_path, test_results_path, dataset_path):
    """
    Tests the model on the dataset.
    """
    # If args.test_mode is 'supersede', we remove the test results file if it exists, so that we can test the model again
    if args.test_mode == 'supersede':  
        remove_if_exists(test_results_path)

    # If the test folder exists at this point, we know that args.test_mode is 'missing' (or 'skip', if we are testing on the train dataset),
    # so we skip testing
    if not test_results_path.exists():   
        # Load the model from the YAML file and quantize it
        if not model_path.exists():
            raise FileNotFoundError(f"Model file {model_path} does not exist. Please train the model first.")
        model = LitPropositionalTransformer.from_yaml(model_path, args.lr, verbose=False) # We don't use verbose True as too much is printed
        model.quantize_weights() # Quantize the weights to 0,1 (int32) before testing
        model.eval()
        print(f"> Loaded model from {model_path} with {model.num_actions} actions and {model.num_predicates} predicates.") 
        if args.verbose:
            print("> Model weights:")
            print(model.W)

        # Load the test dataset
        # NOTE: it is very important that the order of the actions in the training and test datasets is the same, as these determine the action indexes used by the model
        test_dataset = CommonDataset(dataset_path)
        assert test_dataset.num_actions == model.num_actions, \
            f"Number of actions in the test dataset ({test_dataset.num_actions}) does not match the number of actions in the model ({model.num_actions})."      
        print("> Loaded test dataset from", dataset_path)

        # Logger
        logger = TensorBoardLogger(save_dir=experiment_folder, name="logs", version="") if args.log_every_n_steps > 0 else None

        # Data functionality
        test_dataloader = DataLoader(test_dataset, batch_size=32, shuffle=False, collate_fn=collate_fn)
        
        # Trainer
        # NOTE: for test, we always use CPU instead of GPU since CUDA does not allow matrix multiplications with int32 values (which are the datatype of quantized transformer parameters,
        # used for testing)
        trainer = Trainer(
            accelerator          = 'cpu',
            devices              = 1,
            logger               = logger,
            enable_checkpointing = False
        )

        # Obtain the predictions on the test dataset
        # We use predict instead of test, as we do not need the test loop (we only need the predictions)
        pred_output_samples = trainer.predict(model, test_dataloader) # Returns a list of dicts, one per batch in test_dataloader
        pred_output = model.predict_epoch_end(pred_output_samples, dataset_path.stem) # We need to call it manually
        pred_output['traces'] = [[test_dataset.idx_to_actions[a] for a in t] for t in pred_output['traces']] # Convert from action indexes to action names
        print("> Testing completed. Predictions obtained.")

        # Save test results to YAML and also print them to the console if verbose is True
        save_and_print_test_results(pred_output, test_results_path, args.verbose)
        

def main(args):
    # Get ID of the experiment, used to name the experiment folder
    # If args.name is provided, we use it as the experiment ID, otherwise we generate it based on the command-line arguments
    experiment_id = get_experiment_id(args) if args.name is None else args.name

    # Folders where experiment results will be saved
    experiment_folder = args.experiments_dir / experiment_id # Folder where the model and test results will be saved
    model_path = experiment_folder / MODEL_NAME # Path to the model file
    learned_domain_path = experiment_folder / LEARNED_DOMAIN_NAME # Path to the learned domain file (in PDDL format)
    
    # <Training phase>
    # After training, we test on the training dataset
    # For now, we always train the scratch and do not support loading checkpoints (this is not needed since training is very fast)
    if args.train_mode != 'skip': 
        train(args, experiment_folder, model_path, learned_domain_path)

        train_results_path = (experiment_folder / args.train_dataset.stem).with_suffix('.yaml')
        test(args, experiment_folder, model_path, train_results_path, args.train_dataset) # Test on the training dataset

    # <Testing phase> 
    if args.test_mode != 'skip':
        test_results_path = (experiment_folder / args.test_dataset.stem).with_suffix('.yaml') # The test results are saved in a YAML file with the test ID as the name (in case we perform testing)    
        
        test(args, experiment_folder, model_path, test_results_path, args.test_dataset) # Test on the test dataset


if __name__ == "__main__":
    # We set the working directory to the base folder of the repository
    # Thanks to this, we can run this script from anywhere in the repository and the code will still work.
    os.chdir(dirname(dirname(abspath(__file__))))

    args = parse_args()
    validate_and_modify_args(args)

    # Set seed for reproducibility
    seed_everything(args.seed, workers=True) # workers=True ensures that the seed is set for all workers in DataLoaders

    # Train and/or test the model based on the provided arguments
    main(args)