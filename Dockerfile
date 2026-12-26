# Nano-SMCL on a PC: the localisation of the nano-UAV without GAP9 and without its SDK.
#
#   docker build -t nano-smcl .
#   docker run --rm nano-smcl
#
# The demo runs the authors' detector (ONNX) on the drone image of this repository,
# makes synthetic flights on the authors' floor plan (the recordings S1-S10 are not
# published), compiles smcl.c and MCL_utils.c with small stand-in headers for the
# GAP9 SDK (docker/host) and runs the authors' offline mode RUN_FROM_FILE on them.
# The last lines compare the filter as shipped with a copy that has the focal length
# scaled to the 256 x 192 image. PASS or FAIL refers to our own criterion for the
# synthetic flights, not to the paper.
# Options: -e VARIANTS="single focal multi_r multi multi_free" -e FLIGHTS=10 -e SEEDS=6 -e JOBS=2
# The full (not slim) image already contains gcc.
FROM python:3.12

RUN pip install --no-cache-dir numpy==1.26.4 scipy==1.11.4 scikit-image==0.22.0 onnxruntime==1.17.1

WORKDIR /smcl
COPY . /smcl

RUN useradd --create-home demo
USER demo
CMD ["python", "docker/run_demo.py"]
