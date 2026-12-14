import csv
with open("data.csv") as f:
    print(next(csv.DictReader(f))["accuracy"])
