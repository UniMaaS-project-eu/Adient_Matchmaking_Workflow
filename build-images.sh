#!/bin/sh
# Build and push the 4 images.   Usage: ./build-images.sh 1.0.0
# The tag must match the image tags in deploy/*.yaml.
set -e
cd "$(dirname "$0")"
TAG="${1:?Usage: ./build-images.sh <tag>}"

docker build -t unimaas/adient-kg-graphdb:$TAG          ./Adient_KG
docker build -t unimaas/adient-query-generation:$TAG    ./Adient_Query_generation
docker build -t unimaas/adient-formal-model:$TAG        ./Adient_Formal_Model
docker build -t unimaas/adient-planning-scheduling:$TAG ./Adient_Planning_and_Scheduling

docker push unimaas/adient-kg-graphdb:$TAG
docker push unimaas/adient-query-generation:$TAG
docker push unimaas/adient-formal-model:$TAG
docker push unimaas/adient-planning-scheduling:$TAG
echo Done!
