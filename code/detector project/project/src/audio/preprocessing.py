from sklearn.model_selection import train_test_split

def preprocess(X, y, test_size=0.2):
    """
    Splits data into training and validation sets.
    """
    return train_test_split(X, y, test_size=test_size, random_state=42, stratify=y.argmax(axis=1))
