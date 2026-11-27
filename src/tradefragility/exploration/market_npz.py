"""Typed, source-universe-bound historical market storage."""

from __future__ import annotations

import hashlib
import json
import re
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from .concentration import MARKET_COLS, validate_markets, require


VERSION = "tradefragility.market.npz.v1"

IDENTIFIERS = {
    "entity_code",
    "product_code",
    "dominant_partner_code",
}

COUNTS = {"partner_count", "dominant_tie_count"}

PARTITION = re.compile(
    r"(\d{4})_(import|export)_"
    r"(full|persistent_both_endpoints|"
    r"neither_endpoint_uae)\.npz"
)


class MarketNPZ:
    """One typed market partition, without identifier coercion."""

    def __init__(self, entities, products, persistent_entities):
        entities = tuple(entities)
        products = tuple(products)

        for codes in (entities, products):
            require(
                len(codes) > 0
                and len(codes) == len(set(codes))
                and all(
                    isinstance(x, str)
                    and bool(x)
                    and "\x00" not in x
                    for x in codes
                ),
                "Invalid frozen identifier universe",
            )

        self.entities = frozenset(entities)
        self.products = frozenset(products)
        self.persistent = frozenset(persistent_entities)

        require(
            bool(self.persistent)
            and self.persistent <= self.entities,
            "Invalid persistent entity universe",
        )

        require(
            len(self.entities) >= 2,
            "Insufficient partner universe",
        )

        self.max_rows = len(entities) * len(products)
        self.max_partners = len(entities) - 1

        entity_width = max(map(len, entities))
        product_width = max(map(len, products))

        self.dtypes = {}

        for col in MARKET_COLS:
            if col == "product_code":
                dtype = np.dtype(f"<U{product_width}")
            elif col in IDENTIFIERS:
                dtype = np.dtype(f"<U{entity_width}")
            elif col in COUNTS:
                dtype = np.dtype("<i8")
            else:
                dtype = np.dtype("<f8")

            self.dtypes[col] = dtype

        canonical = json.dumps(
            [
                sorted(self.entities),
                sorted(self.products),
                sorted(self.persistent),
            ],
            ensure_ascii=True,
            separators=(",", ":"),
        ).encode("utf-8")

        self.universe_hash = hashlib.sha256(
            canonical
        ).hexdigest()

    def describe(self):
        return {
            "schema_version": VERSION,
            "columns": list(MARKET_COLS),
            "dtypes": {
                k: v.str for k, v in self.dtypes.items()
            },
            "entity_reference_count": len(self.entities),
            "product_reference_count": len(self.products),
            "persistent_entity_count": len(self.persistent),
            "max_market_positions": self.max_rows,
            "max_distinct_partners": self.max_partners,
            "universe_sha256": self.universe_hash,
            "monetary_unit": "thousand current USD",
            "hhi_scale": "0-1",
        }

    def identity(self, path):
        match = PARTITION.fullmatch(Path(path).name)

        require(
            match is not None,
            f"Invalid NPZ partition filename: {path}",
        )

        year, direction, scope = match.groups()
        year = int(year)

        require(
            1995 <= year <= 2024,
            "Historical year outside contract",
        )

        require(
            scope != "neither_endpoint_uae"
            or year in (2022, 2023, 2024),
            "UAE partner restriction outside contract",
        )

        return year, direction, scope

    def metadata(self, path, rows):
        year, direction, scope = self.identity(path)

        require(
            0 <= rows <= self.max_rows,
            "Market partition exceeds reference universe",
        )

        require(
            rows > 0 or scope != "full",
            "Full annual market population is empty",
        )

        return {
            **self.describe(),
            "year": year,
            "direction": direction,
            "scope": scope,
            "rows": int(rows),
        }

    def encode(self, frame):
        require(
            list(frame.columns) == MARKET_COLS,
            "Market schema mismatch",
        )

        require(
            len(frame) <= self.max_rows,
            "Market partition exceeds reference universe",
        )

        arrays = {}

        for col, dtype in self.dtypes.items():
            values = frame[col].to_numpy()

            if not len(values):
                arrays[col] = np.empty(0, dtype=dtype)
                continue

            require(
                not frame[col].isna().any(),
                f"Missing value in {col}",
            )

            if col in IDENTIFIERS:
                universe = (
                    self.products
                    if col == "product_code"
                    else self.entities
                )

                require(
                    all(isinstance(x, str) for x in values)
                    and frame[col].isin(universe).all(),
                    f"Unknown or nonlexical identifier: {col}",
                )

                converted = np.asarray(values, dtype=dtype)

                require(
                    converted.tolist() == values.tolist(),
                    f"Identifier conversion loss: {col}",
                )

            elif col in COUNTS:
                require(
                    values.dtype.kind in "iu"
                    and (values >= 1).all()
                    and (values <= self.max_partners).all(),
                    f"Invalid count representation: {col}",
                )

                converted = values.astype(dtype)

            else:
                require(
                    values.dtype.kind == "f"
                    and values.dtype.itemsize == 8
                    and np.isfinite(values).all(),
                    f"Expected finite Float64 data: {col}",
                )

                converted = values.astype(
                    dtype, copy=False
                )

            arrays[col] = converted

        return arrays

    def validate(self, arrays, path):
        require(
            set(arrays) == set(MARKET_COLS),
            "NPZ array inventory mismatch",
        )

        rows = len(arrays["entity_code"])
        meta = self.metadata(path, rows)

        for col, dtype in self.dtypes.items():
            a = arrays[col]

            require(
                a.ndim == 1
                and a.shape == (rows,)
                and a.dtype == dtype
                and not a.dtype.hasobject,
                f"Invalid NPZ array: {col}",
            )

        frame = pd.DataFrame(
            {c: arrays[c] for c in MARKET_COLS},
            copy=False,
        )

        validate_markets(frame)

        require(
            frame.entity_code.isin(self.entities).all()
            and frame.product_code.isin(self.products).all()
            and frame.dominant_partner_code.isin(
                self.entities
            ).all(),
            "NPZ identifier membership mismatch",
        )

        require(
            frame.entity_code.ne(
                frame.dominant_partner_code
            ).all(),
            "Self-partner found",
        )

        limit = self.max_partners

        if meta["scope"] == "persistent_both_endpoints":
            require(
                frame.entity_code.isin(self.persistent).all()
                and frame.dominant_partner_code.isin(
                    self.persistent
                ).all(),
                "Persistent endpoint membership mismatch",
            )
            limit = len(self.persistent) - 1

        if meta["scope"] == "neither_endpoint_uae":
            require(
                frame.entity_code.ne("784").all()
                and frame.dominant_partner_code.ne("784").all(),
                "UAE endpoint found in restricted market",
            )

            limit -= int("784" in self.entities)

        require(
            (frame.partner_count <= limit).all(),
            "Partner count exceeds eligible universe",
        )

        if rows:
            c1 = frame.top1_value / frame.market_value
            c3 = frame.top3_value / frame.market_value

            require(
                (c3 <= np.minimum(3 * c1, 1) + 1e-12).all(),
                "Top-three share exceeds mathematical bound",
            )

        return frame

    def _inspect_archive(self, stream, path):
        expected = {
            f"{c}.npy" for c in MARKET_COLS
        } | {"__meta__.npy"}

        sizes = []

        with zipfile.ZipFile(stream) as archive:
            infos = archive.infolist()
            names = [item.filename for item in infos]

            require(
                len(names) == len(set(names))
                and set(names) == expected,
                "Unexpected NPZ archive members",
            )

            for item in infos:
                field = item.filename[:-4]

                with archive.open(item) as entry:
                    version = np.lib.format.read_magic(entry)

                    if version == (1, 0):
                        reader = (
                            np.lib.format
                            .read_array_header_1_0
                        )
                    elif version == (2, 0):
                        reader = (
                            np.lib.format
                            .read_array_header_2_0
                        )
                    else:
                        raise ValueError(
                            "Unsupported NPY header version"
                        )

                    shape, fortran, dtype = reader(entry)
                    offset = entry.tell()

                require(
                    not dtype.hasobject,
                    "Object arrays are prohibited",
                )

                if field == "__meta__":
                    require(
                        shape == ()
                        and dtype.kind == "U"
                        and 0 < dtype.itemsize <= 65536,
                        "Invalid NPZ metadata header",
                    )

                    payload = dtype.itemsize

                else:
                    require(
                        dtype == self.dtypes[field]
                        and len(shape) == 1
                        and 0 <= shape[0] <= self.max_rows,
                        f"Unsafe NPY shape or dtype: {field}",
                    )

                    sizes.append(shape[0])
                    payload = shape[0] * dtype.itemsize

                require(
                    item.file_size == offset + payload,
                    f"NPY payload length mismatch: {field}",
                )

        require(
            len(set(sizes)) == 1,
            "Inconsistent NPZ array lengths",
        )

        rows = sizes[0]
        self.metadata(path, rows)

        return rows

    def _load_arrays(self, path, usecols=None):
        path = Path(path)

        cols = (
            list(MARKET_COLS)
            if usecols is None
            else list(usecols)
        )

        require(
            len(cols) == len(set(cols))
            and set(cols) <= set(MARKET_COLS),
            "Invalid NPZ column projection",
        )

        with path.open("rb") as stream:
            rows = self._inspect_archive(stream, path)
            stream.seek(0)

            with np.load(
                stream, allow_pickle=False
            ) as archive:
                metadata = json.loads(
                    archive["__meta__"].item()
                )

                require(
                    metadata == self.metadata(path, rows),
                    "NPZ partition metadata mismatch",
                )

                arrays = {col: archive[col] for col in cols}

        return arrays

    def read(self, path, usecols=None):
        arrays = self._load_arrays(path, usecols)

        if usecols is None:
            return self.validate(arrays, path)

        # Projections are used only after the complete annual
        # partition has passed full validation.
        return pd.DataFrame(arrays, copy=False)

    @staticmethod
    def exact_agreement(a, b):
        if set(a) != set(b):
            return False

        for col in a:
            x, y = a[col], b[col]

            if x.dtype != y.dtype or x.shape != y.shape:
                return False

            if x.dtype.kind == "f":
                if not np.array_equal(
                    x.view("<u8"), y.view("<u8")
                ):
                    return False
            elif not np.array_equal(x, y):
                return False

        return True

    def write(self, path, frame):
        path = Path(path)

        arrays = self.encode(frame)
        self.validate(arrays, path)

        meta = self.metadata(path, len(frame))
        path.parent.mkdir(parents=True, exist_ok=True)

        created = False

        try:
            # Existing partitions cannot be overwritten.
            with path.open("xb") as stream:
                created = True

                np.savez_compressed(
                    stream,
                    __meta__=np.asarray(
                        json.dumps(
                            meta,
                            sort_keys=True,
                            separators=(",", ":"),
                        )
                    ),
                    **arrays,
                )

            back = self._load_arrays(path)
            self.validate(back, path)

            require(
                self.exact_agreement(arrays, back),
                "Exact NPZ numerical readback failed",
            )

            return {
                "rows": len(frame),
                "bytes": path.stat().st_size,
                "exact_readback": True,
            }

        except BaseException:
            if created:
                path.unlink(missing_ok=True)
            raise
