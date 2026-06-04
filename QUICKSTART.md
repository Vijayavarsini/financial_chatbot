# QUICKSTART.md

# Financial Research Copilot - Quick Start (5 Minutes)

## TL;DR

```bash
# 1. Install
pip install -r requirements.txt

# 2. Run
streamlit run app.py

# 3. Paste an article and click "Analyze"
```

That's it! The app opens at http://localhost:8501

---

## What You'll See

```
Financial Research Copilot
├── 📝 Document Summary
├── 😊 Sentiment Analysis & 😠 Emotional Signals  
├── 📈 Trading Analysis (BUY/HOLD/SELL stance)
├── 💹 Price Chart with Indicators (if ticker provided)
├── 🔍 Verification & Confidence Scores
├── 📚 Retrieved Evidence (RAG chunks)
└── ⚖️ Legal Disclaimer
```

---

## Example Input

Paste any financial text:
- News articles
- Earnings call transcripts
- Market commentary
- Analyst reports

**Optional:** Add a stock ticker (e.g., AAPL, TSLA)

---

## Example Outputs

### Summary
> Apple's Q4 earnings beat expectations with strong services growth and improved margins. Management raised forward guidance, citing momentum from AI initiatives and stabilized supply chains.

### Sentiment
- **Label:** POSITIVE
- **Confidence:** 94%

### Trading Signal
- **Stance:** BUY
- **Score:** 0.52
- **Reasoning:** Positive sentiment (0.70) + price momentum (0.38)

### Verification
- **Support:** 87% of claims verified
- **Signal:** HIGH confidence

---

## Sample Articles Included

Don't have an article? Use these samples:
1. **Tech Earnings** - Apple beats Q4 (with AAPL ticker)
2. **Banking Crisis** - Regional bank stress
3. **Clean Energy** - Policy-driven sector rally (with TAN ticker)
4. **M&A Deal** - Mega-merger announcement
5. **Macro Recession** - Economic weakness (with SPY ticker)

---

## No Article, Just a Ticker?

You can still analyze price action alone:
1. Leave article text empty
2. Enter a ticker
3. Click "Analyze"

Returns current technical indicators without sentiment.

---

## Keyboard Shortcut

On the Streamlit app:
- Press `R` to rerun
- Press `S` to save screenshot
- Press `C` to clear cache

---

## First Time Slow?

Models download on first use (~30 seconds). Subsequent runs are faster! ⚡

---

## Run Tests Instead of UI

```bash
python test_copilot.py
```

Tests 5 scenarios and prints results to terminal.

---

## Common Questions

**Q: Is this financial advice?**
A: No! For educational purposes only. Always consult a qualified advisor.

**Q: Can it execute trades?**
A: No! By design. It only suggests ideas that require human review.

**Q: Does it work offline?**
A: No, needs internet for Yahoo Finance data. Models are cached locally.

**Q: What about privacy?**
A: All processing is local. No data sent to external servers except Yahoo Finance.

**Q: What if it breaks?**
A: See [SETUP_GUIDE.md](SETUP_GUIDE.md) troubleshooting section.

---

## Next: Deeper Dive

- Architecture details → [README.md](README.md)
- Setup troubleshooting → [SETUP_GUIDE.md](SETUP_GUIDE.md)
- Try the test suite → `python test_copilot.py`

---

## 🎯 You're Ready!

Open a terminal, activate your venv, and run:

```bash
streamlit run app.py
```

Then paste an article and click **Analyze** 🚀
