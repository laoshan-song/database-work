# Deterministic simulated predictions for the database course.
import csv
import random
import sys
from pathlib import Path

seed = int(sys.argv[1]) if len(sys.argv)>1 else 42
rng = random.Random(seed)
with Path(__file__).with_name("raw_data.csv").open() as f:
    labels = [int(row['label']) for row in csv.DictReader(f)]
for epoch, errors in zip(range(0, 51, 10), {
    42: [380,262,173,128,102,77],
    2026: [374,238,157,121,88,74],
}[seed]):
    fn = (errors+1)//2
    fp = errors-fn
    flipped = set(rng.sample([i for i,y in enumerate(labels) if y],fn)
                  + rng.sample([i for i,y in enumerate(labels) if not y],fp))
    predictions = [y ^ int(i in flipped) for i,y in enumerate(labels)]
    tp = sum(y*p for y,p in zip(labels,predictions))
    accuracy = sum(y==p for y,p in zip(labels,predictions))/len(labels)
    print(epoch, round(accuracy,3), round(2*tp/(2*tp+fp+fn),3))
