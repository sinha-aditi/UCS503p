import pandas as pd # type: ignore

def load_dataset(path):
    return pd.read_csv(path)