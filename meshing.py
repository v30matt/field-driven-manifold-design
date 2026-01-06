import os
import subprocess
from ansys.fluent.core import launch_fluent

# ----------------------------------------------------------------------------
# 0) CONFIGURATION
# ----------------------------------------------------------------------------
HPC_USER = "example"
HPC_HOST = "example-domain.com"
HPC_BASE_PATH = "hpc_base_path"
LOCAL_BASE_PATH = "local_base_path"
JOURNAL_FILE_LOCAL = "path_to_local_journal_file"
REMOTE_JOURNAL_PATH = "path_to_remote_journal"

# Ask for iteration number
it = input("Enter iteration number (e.g. 0, 1, 2, ...): ").strip()

mesh_in = os.path.join(LOCAL_BASE_PATH, f"project_name_it.{it}", f"project_name_it.{it}.msh")
case_out_local = f"{LOCAL_BASE_PATH}/project_name_it.{it}/project_name_it.{it}.cas.h5"
case_out_remote = f"{HPC_BASE_PATH}/project_name_it.{it}"

print(f"▶ Iteration {it}")
print(f"  Mesh: {mesh_in}")
print(f"  Case out: {case_out_local}")

# ----------------------------------------------------------------------------
# 1) Meshing
# ----------------------------------------------------------------------------
meshing = launch_fluent(mode="meshing", precision="double", processor_count=4)
workflow = meshing.workflow
workflow.InitializeWorkflow(WorkflowType="Watertight Geometry")

workflow.TaskObject["Import Geometry"].Arguments.set_state({
    "FileFormat": "Mesh",
    "ImportCadPreferences": {"CISeparation": "region", "MaxFacetLength": 0},
    "LengthUnit": "mm",
    "MeshFileName": mesh_in,
    "MeshUnit": "mm",
})
workflow.TaskObject["Import Geometry"].Execute()

workflow.TaskObject["Add Local Sizing"].AddChildAndUpdate(DeferUpdate=False)
workflow.TaskObject["Generate the Surface Mesh"].Arguments.set_state({
    "CFDSurfaceMeshControls": {"MaxSize": 2, "MinSize": 0.1},
})
workflow.TaskObject["Generate the Surface Mesh"].Execute()

workflow.TaskObject["Describe Geometry"].UpdateChildTasks(SetupTypeChanged=False)
workflow.TaskObject["Generate the Surface Mesh"].InsertNextTask(CommandName="ImproveSurfaceMesh")
workflow.TaskObject["Improve Surface Mesh"].Arguments.set_state({
    "FaceQualityLimit": 0.7,
    "SMImprovePreferences": {
        "AdvancedImprove": "no",
        "AllowDefeaturing": "no",
        "SIQualityCollapseLimit": 0.85,
        "SIQualityIterations": 5,
        "SIQualityMaxAngle": 160,
        "SIRemoveStep": "no",
        "SIStepQualityLimit": 0,
        "SIStepWidth": 0,
        "ShowSMImprovePreferences": False,
    },
})
workflow.TaskObject["Improve Surface Mesh"].Execute()

workflow.TaskObject["Describe Geometry"].Arguments.set_state({
    "NonConformal": "No",
    "SetupType": "The geometry consists of only fluid regions with no voids",
    "WallToInternal": "Yes",
})
workflow.TaskObject["Describe Geometry"].Execute()
workflow.TaskObject["Update Boundaries"].Execute()
workflow.TaskObject["Update Regions"].Execute()

workflow.TaskObject["Add Boundary Layers"].Arguments.set_state({
    "LocalPrismPreferences": {"Continuous": "Continuous"},
    "NumberOfLayers": 15,
})
workflow.TaskObject["Add Boundary Layers"].AddChildAndUpdate(DeferUpdate=False)

workflow.TaskObject["Generate the Volume Mesh"].Arguments.set_state({"VolumeFill": "poly-hexcore"})
workflow.TaskObject["Generate the Volume Mesh"].Execute()

workflow.TaskObject["Generate the Volume Mesh"].InsertNextTask(CommandName="ImproveVolumeMesh")
workflow.TaskObject["Improve Volume Mesh"].Arguments.set_state({
    "CellQualityLimit": 0.15,
    "QualityMethod": "Orthogonal",
    "VMImprovePreferences": {"ShowVMImprovePreferences": False, "VIQualityIterations": 5},
})
workflow.TaskObject["Improve Volume Mesh"].Execute()

print("✅ Meshing finished, switching to solver...")

# ----------------------------------------------------------------------------
# 2) Solver setup
# ----------------------------------------------------------------------------
solver = meshing.switch_to_solver()

viscous = solver.setup.models.viscous
viscous.model = "k-omega"
viscous.k_omega_model = "sst"

solver.tui.define.materials.copy("fluid", "ethyl-alcohol-liquid") 
solver.setup.cell_zone_conditions.fluid["fluid"].material = "ethyl-alcohol-liquid"

solver.setup.boundary_conditions.pressure_inlet["pressure-inlet"].momentum.gauge_total_pressure.value = xx
solver.setup.boundary_conditions.pressure_inlet["pressure-inlet"].momentum.supersonic_or_initial_gauge_pressure.value = xx

for name in solver.setup.boundary_conditions.mass_flow_outlet:
    solver.setup.boundary_conditions.mass_flow_outlet[name].momentum.mass_flow_rate.value = xx

solver.setup.reference_values.pressure = 1e5
solver.tui.solve.monitors.residual.convergence_criteria("1e-5","1e-5","1e-5","1e-5","1e-5","1e-5")

print("✅ Solver setup finished, saving case...")
solver.tui.file.write_case(case_out_local)
print(f"✅ Case written to {case_out_local}")

# ----------------------------------------------------------------------------
# 3) Upload to HPC
# ----------------------------------------------------------------------------
print("⬆ Uploading case to HPC...")
subprocess.run(["ssh", f"{HPC_USER}@{HPC_HOST}", f"mkdir -p {case_out_remote}"], check=True)
subprocess.run(["scp", case_out_local, f"{HPC_USER}@{HPC_HOST}:{case_out_remote}"], check=True)
print(f"✅ Uploaded to {HPC_HOST}:{case_out_remote}")

# ----------------------------------------------------------------------------
# 4) Update journal file
# ----------------------------------------------------------------------------
print("🛠 Updating local journal file...")
with open(JOURNAL_FILE_LOCAL, "r", encoding="utf-8") as f:
    jou_content = f.read()

import re
new_jou_content = re.sub(r"project_name_it\.\d+", f"project_name_it.{it}", jou_content)

with open(JOURNAL_FILE_LOCAL, "w", encoding="utf-8") as f:
    f.write(new_jou_content)

# Re-upload journal file
subprocess.run(["scp", JOURNAL_FILE_LOCAL, f"{HPC_USER}@{HPC_HOST}:{REMOTE_JOURNAL_PATH}"], check=True)
print("✅ Journal file updated and uploaded")

# ----------------------------------------------------------------------------
# 5) Start job on HPC
# ----------------------------------------------------------------------------
print("🚀 Starting simulation on HPC...")
subprocess.run([
    "ssh",
    f"{HPC_USER}@{HPC_HOST}",
    f"sbatch solve.sh"
], check=True)

print("✅ HPC job launched successfully!")
