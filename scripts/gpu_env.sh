# /media/Storage is mounted noexec, so Triton's bundled compilers can't run from .venv.
# Copies of them live in an executable folder; source this before GPU runs.
TB=${TRITON_BIN_DIR:-/tmp/claude-1000/s/267176307884/scratchpad/triton-bin}
export TRITON_PTXAS_PATH=$TB/ptxas TRITON_CUOBJDUMP_PATH=$TB/cuobjdump TRITON_NVDISASM_PATH=$TB/nvdisasm
