"""Trois architectures de recommandation TensorFlow/Keras."""
import os
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
os.environ.setdefault("TF_NUM_INTRAOP_THREADS", "3")
os.environ.setdefault("TF_NUM_INTEROP_THREADS", "2")

import keras
from keras import layers, ops
import numpy as np

from .features import FEATURES

MODELS = ("NCF", "DeepFM", "DeuxTours")


@keras.saving.register_keras_serializable(package="fashion")
class FactorInteractions(layers.Layer):
    def call(self, fields):
        return .5 * ops.sum(ops.square(ops.sum(fields, axis=1))
                             - ops.sum(ops.square(fields), axis=1), axis=-1, keepdims=True)


def build(name, users, items, categories):
    uid = keras.Input((), dtype="int32", name="uid")
    iid = keras.Input((), dtype="int32", name="iid")
    user = layers.Embedding(users+1, 24, embeddings_initializer="glorot_uniform")(uid)
    item = layers.Embedding(items+1, 24, embeddings_initializer="glorot_uniform")(iid)
    if name == "NCF":
        inputs = {"uid": uid, "iid": iid}
        features = layers.Concatenate()([user, item, layers.Multiply()([user, item])])
        prediction = layers.Dense(1, activation="sigmoid")(
            layers.Dense(24, activation="relu")(layers.Dense(48, activation="relu")(features)))
    else:
        cat = keras.Input((3,), dtype="int32", name="cat")
        numeric = keras.Input((len(FEATURES),), name="numeric")
        inputs = {"uid": uid, "iid": iid, "cat": cat, "numeric": numeric}
        category = [layers.Embedding(size+1, 24)(cat[:, index]) for index, size in enumerate(categories)]
        if name == "DeepFM":
            fields = [user, item, *category]
            stacked = ops.stack(fields, axis=1)
            fm = FactorInteractions()(stacked)
            flat = layers.Concatenate()([*fields, numeric])
            deep = layers.Dense(1)(layers.Dense(24, activation="relu")(
                layers.Dense(48, activation="relu")(flat)))
            prediction = layers.Activation("sigmoid")(layers.Add()([fm, deep, layers.Dense(1)(flat)]))
        elif name == "DeuxTours":
            # Les entrées de chaque tour peuvent être calculées indépendamment.
            ucat = keras.Input((3,), dtype="int32", name="ucat")
            inputs["ucat"] = ucat
            preferred = [layers.Embedding(size+1, 12)(ucat[:, index])
                         for index, size in enumerate(categories)]
            u = layers.Dense(24)(layers.Dense(48, activation="relu")(
                layers.Concatenate()([user, *preferred, numeric[:, :2]])))
            p = layers.Dense(24)(layers.Dense(48, activation="relu")(
                layers.Concatenate()([item, *category, numeric[:, 2:4]])))
            similarity = layers.Dot(axes=1, normalize=True)([u, p])
            prediction = layers.Dense(1, activation="sigmoid")(similarity)
        else:
            raise ValueError(name)
    model = keras.Model(inputs, prediction, name=name)
    model.compile(optimizer=keras.optimizers.Adam(learning_rate=.002), loss="binary_crossentropy")
    return model


def model_inputs(model, arrays):
    return {tensor.name: arrays[tensor.name] for tensor in model.inputs}


def train(model, x, y, epochs, seed, batch_size=1024):
    x = model_inputs(model, x)
    rng = np.random.default_rng(seed)
    losses = []
    for _ in range(epochs):
        order = rng.permutation(len(y))
        model.reset_metrics()
        for start in range(0, len(y), batch_size):
            indexes = order[start:start+batch_size]
            loss = model.train_on_batch({key: values[indexes] for key, values in x.items()},
                                        y[indexes, None])
        losses.append(float(loss))
    return losses


def predict(model, arrays, batch_size=16384):
    inputs = model_inputs(model, arrays)
    count = len(next(iter(inputs.values())))
    if not count:
        return np.empty(0, dtype="float32")
    return np.concatenate([np.asarray(model({key: value[i:i+batch_size] for key, value in inputs.items()},
                                           training=False)).ravel()
                           for i in range(0, count, batch_size)])


def scale(values):
    if not len(values):
        return values
    extent = float(np.ptp(values))
    if extent < 1e-8:
        return np.zeros_like(values)
    return (values - np.min(values))/extent
