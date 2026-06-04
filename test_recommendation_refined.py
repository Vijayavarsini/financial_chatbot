#!/usr/bin/env python
"""Regression tests for refined technical recommendation logic."""

from backend.feature_engine import generate_recommendation


def _context(close_hist, upper=110.0, lower=90.0):
    return {
        "indicators": {
            "close": close_hist,
            "bb_upper": [upper] * len(close_hist),
            "bb_lower": [lower] * len(close_hist),
        }
    }


def _assert_case(name, latest, ctx, expected):
    out = generate_recommendation({"date": "2026-03-27", **latest}, context=ctx)
    got = out["recommendation"]
    assert got == expected, f"{name}: expected {expected}, got {got}. reason={out.get('reason')}"
    print(f"[PASS] {name}: {got}")


def run():
    # 1) Mixed bearish case should not be aggressive SELL.
    _assert_case(
        "mixed_bearish_neutral_momentum",
        {
            "close": 96,
            "sma20": 100,
            "sma50": 104,
            "rsi14": 50,
            "bb_upper": 110,
            "bb_lower": 90,
        },
        _context([110, 109, 108, 107, 106, 104, 103, 101, 99, 98, 96]),
        "HOLD",
    )

    # 2) Near lower band + oversold RSI should support BUY.
    _assert_case(
        "oversold_lower_band_reversal",
        {
            "close": 90.5,
            "sma20": 95,
            "sma50": 98,
            "rsi14": 24,
            "bb_upper": 110,
            "bb_lower": 90,
        },
        _context([103, 102, 101, 100, 99, 98, 97, 96, 95, 93, 90.5]),
        "BUY",
    )

    # 3) Six-level outputs remain reachable.
    _assert_case(
        "level_strong_buy",
        {
            "close": 90,
            "sma20": 88,
            "sma50": 86,
            "rsi14": 19,
            "bb_upper": 110,
            "bb_lower": 90,
        },
        _context([82, 83, 84, 85, 86, 87, 88, 89, 90, 91, 90]),
        "STRONG BUY",
    )
    _assert_case(
        "level_hold",
        {
            "close": 100,
            "sma20": 100,
            "sma50": 100,
            "rsi14": 50,
            "bb_upper": 110,
            "bb_lower": 90,
        },
        _context([100, 100, 100, 100, 100, 100, 100, 100, 100, 100, 100]),
        "HOLD",
    )
    _assert_case(
        "level_weak_sell",
        {
            "close": 109.5,
            "sma20": 104,
            "sma50": 100,
            "rsi14": 75,
            "bb_upper": 110,
            "bb_lower": 90,
        },
        _context([98, 99, 100, 101, 102, 103, 104, 105, 107, 108, 109.5]),
        "WEAK SELL",
    )
    _assert_case(
        "level_sell",
        {
            "close": 109.8,
            "sma20": 112,
            "sma50": 108,
            "rsi14": 76,
            "bb_upper": 110,
            "bb_lower": 90,
        },
        _context([114, 113, 112, 111, 110.8, 110.5, 110.2, 110.0, 109.9, 109.85, 109.8]),
        "SELL",
    )
    _assert_case(
        "level_strong_sell",
        {
            "close": 112,
            "sma20": 115,
            "sma50": 118,
            "rsi14": 85,
            "bb_upper": 110,
            "bb_lower": 90,
        },
        _context([126, 125, 124, 123, 122, 121, 120, 118, 116, 114, 112]),
        "STRONG SELL",
    )


if __name__ == "__main__":
    run()
