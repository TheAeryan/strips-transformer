"""
Script for making three plots, showing how the train_acc, test_acc and planning_acc (for the best seed) vary depending on the size of the training dataset.

Experiments are done in blocksworld 8b init-atoms (for STRIPS only goal-atoms and for vanilla all-atoms for goal-<atom> actions). We use 3 seeds.
"""

import matplotlib.pyplot as plt

# Dataset sizes (X axis)
dataset_sizes = [1000, 5000, 10000, 20000, 50000, 100000, 200000, 500000]

# Results below are not the mean value, but value for best seed!

# ======================
# STRIPS Transformer
# ======================
strips_train_acc = [0.182, 0.539, 0.876, 0.896, 0.989, .979, 0.962, 0.999]
strips_test_acc  = [0.012, 0.081, 0.386, 0.392, 0.870, .648, 0.621, 0.923]
strips_plan_acc  = [0.0, 0.03, 0.32, 0.53,  0.99, 0.94, 0.91,  0.99] # Now with gbfs+FF

# ======================
# Vanilla Transformer
# ======================
vanilla_train_acc = [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0]
vanilla_test_acc  = [0.166, 0.915, 0.955, 0.997, 0.997, 0.999, 0.999, 1.0]
vanilla_plan_acc  = [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0] # Now with gbfs+FF

# ======================
# Plot: Train Accuracy
# ======================
plt.figure()
plt.plot(dataset_sizes, strips_train_acc, marker='o', label='STRIPS')
plt.plot(dataset_sizes, vanilla_train_acc, marker='o', label='Vanilla')
plt.ylim(-0.05, 1.05) 
plt.xscale("log")
plt.xlabel('Dataset size')
plt.ylabel('Train accuracy')
plt.title('Train Accuracy vs Dataset Size')
plt.legend(loc="lower right")
plt.grid(True)
plt.tight_layout()
plt.savefig('train_acc_plot.jpg', dpi=300, bbox_inches="tight")

# ======================
# Plot: Test Accuracy
# ======================
plt.figure()
plt.plot(dataset_sizes, strips_test_acc, marker='o', label='STRIPS')
plt.plot(dataset_sizes, vanilla_test_acc, marker='o', label='Vanilla')
plt.ylim(-0.05, 1.05) 
plt.xscale("log")
plt.xlabel('Dataset size')
plt.ylabel('Test accuracy')
plt.title('Test Accuracy vs Dataset Size')
plt.legend(loc="lower right")
plt.grid(True)
plt.tight_layout()
plt.savefig('test_acc_plot.jpg', dpi=300, bbox_inches="tight")

# ======================
# Plot: Plan Accuracy
# ======================
plt.figure()
plt.plot(dataset_sizes, strips_plan_acc, marker='o', label='STRIPS')
plt.plot(dataset_sizes, vanilla_plan_acc, marker='o', label='Vanilla')
plt.ylim(-0.05, 1.05)
plt.xscale("log")
plt.xlabel('Dataset size')
plt.ylabel('Plan accuracy')
plt.title('Plan Accuracy vs Dataset Size')
plt.legend(loc="lower right")
plt.grid(True)
plt.tight_layout()
plt.savefig('plan_acc_plot.jpg', dpi=300, bbox_inches="tight")