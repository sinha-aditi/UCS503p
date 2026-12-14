#Evaluator checks the accuracy of the trained model.
from sklearn.metrics import classification_report, accuracy_score

def evaluate(model, X_test, y_test, label="Model"):
    preds = model.predict(X_test)
    
    # handle softmax or sigmoid outputs
    if preds.ndim == 2 and preds.shape[1] > 1:
        preds = preds.argmax(axis=1)
    else:
        preds = (preds > 0.5).astype("int32")

    if y_test.ndim == 2 and y_test.shape[1] > 1:
        y_true = y_test.argmax(axis=1)
    else:
        y_true = y_test
    
    acc = accuracy_score(y_true, preds)
    print(f"\n[{label}] Accuracy: {acc:.4f}")
    print(classification_report(y_true, preds))

    return acc
