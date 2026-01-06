#!/bin/bash
# SLURM job options
#SBATCH --job-name=fluent_transient
#SBATCH --ntasks=48
#SBATCH --time=28:00:00
#SBATCH --mem-per-cpu=2G
# Navigate to the working directory
cd /cluster/home/user/path-to-working-directory
# Load the appropriate module for Fluent
module load fluent/24.2
# Run Fluent
fluent 3ddp -t48 -g -i "journal_template.jou" > "pipeline.out" 2>&1