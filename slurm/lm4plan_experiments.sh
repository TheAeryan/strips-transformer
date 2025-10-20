#!/bin/bash

#SBATCH --nodes=1                   # Number of nodes
#SBATCH --ntasks-per-node=1         # Number of tasks per node
#SBATCH --cpus-per-task=8           # CPU cores per task
#SBATCH --gpus-per-node=1           # GPUs per node
#SBATCH --mem=5g                   # Memory allocation

conda activate model-learning-transformers

# --- New experiments for the LM4Plan Workshop (table 1) ---
# We use small batch and more training its to improve results
# We use the same datasets

# Nuevos hiperparámetros
# Batch size 8
# Train steps 100k
# lr 0.02

BATCH_SIZE=8
LR=0.02
TRAIN_ITS=100000
NUM_REPEATS=10

#SAMPLES="50 100 200 500 1000 2000"
#SAMPLES_TOY="50 100 200 500"


# Toy problem (simple domain)

# for N in $SAMPLES_TOY; do
#     for S in $(seq 1 $NUM_REPEATS); do
#         echo "Running toy with size ${N} and seed ${S}"

#         python -m src.train_and_test --datasets-dir data/lm4plan_datasets --experiments-dir lm4plan_new_experiments \
#             --train-mode missing --test-mode missing --device cuda \
#             --train-dataset "toy_train_${N}" --test-dataset toy_test \
#             --num-predicates 3 --weight-init-method u \
#             --train-steps $TRAIN_ITS --batch-size $BATCH_SIZE --verbose --lr $LR \
#             --bce-weight 0.9 --focal-coeff 3 --seed $S
#     done
# done

# Blocksworld 2 blocks

# for N in $SAMPLES; do
#     for S in $(seq 1 $NUM_REPEATS); do
#         echo "Running bw-2b with size ${N} and seed ${S}"

#         python -m src.train_and_test --datasets-dir data/lm4plan_datasets --experiments-dir lm4plan_new_experiments \
#             --train-mode missing --test-mode missing --device cuda \
#             --train-dataset "bw_2b_train_${N}" --test-dataset bw_2b_test \
#             --num-predicates 9 --weight-init-method u \
#             --train-steps $TRAIN_ITS --batch-size $BATCH_SIZE --verbose --lr $LR \
#             --bce-weight 0.9 --focal-coeff 3 --seed $S
#     done
# done

# Blocksworld 3 blocks

# for N in $SAMPLES; do
#     for S in $(seq 1 $NUM_REPEATS); do
#         echo "Running bw-3b with size ${N} and seed ${S}"

#         python -m src.train_and_test --datasets-dir data/lm4plan_datasets --experiments-dir lm4plan_new_experiments \
#             --train-mode missing --test-mode missing --device cuda \
#             --train-dataset "bw_3b_train_${N}" --test-dataset bw_3b_test \
#             --num-predicates 16 --weight-init-method u \
#             --train-steps $TRAIN_ITS --batch-size $BATCH_SIZE --verbose --lr $LR \
#             --bce-weight 0.9 --focal-coeff 3 --seed $S
#     done
# done

# Ferry 1 car

# for N in $SAMPLES; do
#     for S in $(seq 1 $NUM_REPEATS); do
#         echo "Running ferry-1c with size ${N} and seed ${S}"

#         python -m src.train_and_test --datasets-dir data/lm4plan_datasets --experiments-dir lm4plan_new_experiments \
#             --train-mode missing --test-mode missing --device cuda \
#             --train-dataset "ferry_1c_train_${N}" --test-dataset ferry_1c_test \
#             --num-predicates 6 --weight-init-method u \
#             --train-steps $TRAIN_ITS --batch-size $BATCH_SIZE --verbose --lr $LR \
#             --bce-weight 0.9 --focal-coeff 3 --seed $S
#     done
# done

# Ferry 2 cars

 for N in $SAMPLES; do
     for S in $(seq 1 $NUM_REPEATS); do
         echo "Running ferry-2c with size ${N} and seed ${S}"

         python -m src.train_and_test --datasets-dir data/lm4plan_datasets --experiments-dir lm4plan_new_experiments \
             --train-mode missing --test-mode missing --device cuda \
             --train-dataset "ferry_2c_train_${N}" --test-dataset ferry_2c_test \
             --num-predicates 9 --weight-init-method u \
             --train-steps $TRAIN_ITS --batch-size $BATCH_SIZE --verbose --lr $LR \
             --bce-weight 0.9 --focal-coeff 3 --seed $S
     done
done