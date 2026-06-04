"""
Sample financial articles for testing the Financial Research Copilot.
These are realistic but fictional market scenarios.
"""

SAMPLE_ARTICLES = {
    "tech_earnings_beat": """
    APPLE BEATS Q4 EARNINGS EXPECTATIONS WITH STRONG SERVICES GROWTH
    
    Apple Inc. reported fiscal Q4 2023 earnings that surpassed Wall Street expectations,
    driven by robust demand for iPhone 15 Pro and sustained growth in Services.
    
    Key Highlights:
    - Revenue: $119.6 billion (+5% YoY), beating analyst estimates of $118.2 billion
    - Net Income: $29.9 billion (+5% YoY), indicating strong operational efficiency
    - iPhone revenue: $43.8 billion, up 4% despite China headwinds
    - Services: $22.3 billion (+12% YoY), marking the strongest growth segment
    - Gross Margin: 46.2%, up from 45.1% last quarter, driven by favorable product mix
    - Earnings Per Share (EPS): $2.18, beating expectations of $2.10
    
    Management Commentary:
    CEO Tim Cook expressed optimism about upcoming AI integration in products,
    noting that "the installed base reached an all-time high of 2.1 billion devices."
    The company emphasized the success of spatial computing initiatives through Vision Pro.
    
    Guidance:
    Apple provided Q1 guidance of $120-124 billion, suggesting continued resilience.
    Supply chain constraints have normalized, enabling better inventory management.
    
    Market Reaction:
    Stock futures surged 3.2% in after-hours trading following the announcement.
    Analyst upgrades followed from major investment banks, citing positive momentum.
    """,
    
    "bank_stress": """
    REGIONAL BANKS FACE HEADWINDS AS INTEREST RATE CUT EXPECTATIONS MOUNT
    
    A coalition of regional banks is sounding alarms over deteriorating loan quality
    and compressed net interest margins as the Federal Reserve signals potential rate cuts
    in the coming quarters.
    
    Economic Concerns:
    - Net interest margin compression expected to accelerate through Q1 2024
    - Commercial real estate delinquencies rising at fastest pace in 18 months
    - Office vacancy rates hovering near 20% in major metros
    - Deposit flight to Treasury securities intensified last week
    
    Stress Indicators:
    - Three major regional banks issued profit warnings yesterday
    - Commercial real estate loans represent 22% of typical regional bank portfolio
    - Deposit outflows averaging $1.2 billion per day across sector
    - Risk of cascading defaults among overleveraged borrowers
    
    Regulatory Environment:
    - Federal Reserve stress tests show several banks below capital requirements
    - FDIC monitoring 23 banks on heightened alert status
    - Regulators tightening commercial real estate lending standards
    
    Analyst Sentiment:
    "The sector is facing a perfect storm," warns Goldman Sachs analysts.
    "Rising defaults combined with margin compression creates unsustainable dynamics."
    Multiple consensus downgrades to 'REDUCE' have emerged this week.
    
    Market Implications:
    Banking sector underperformed S&P 500 by 450 bps over last 30 days.
    Credit default swap spreads on regional banks widened 80 basis points.
    """,
    
    "energy_transition": """
    CLEAN ENERGY STOCKS RALLY ON POSITIVE CLIMATE POLICY DEVELOPMENTS
    
    Renewable energy and electric vehicle stocks surged on news of expanded tax credits
    and infrastructure investments aimed at accelerating the energy transition.
    
    Policy Catalysts:
    - Congress approved $50 billion in additional clean energy tax credits
    - Electric vehicle tax credits expanded to include used vehicles
    - Battery manufacturing incentives tripled through 2026
    - $15 billion allocated to grid modernization projects
    
    Market Winners:
    - Solar panel manufacturers up 8-12% on the news
    - EV component suppliers rallying hard on expanded domestic manufacturing credits
    - Grid infrastructure companies posting 10-year high valuations
    - Battery storage firms signing record long-term contracts
    
    Industry Drivers:
    - Capacity additions for renewable generation exceed coal retirements for 5th consecutive year
    - Average EV price parity with ICE vehicles achieved in several segments
    - Lithium and cobalt prices stabilizing from recent peaks
    
    Investment Thesis:
    Long-term tailwinds remain intact despite short-term volatility.
    Analysts raise price targets citing accelerating adoption curves and policy support.
    Institutional investors increasing clean tech allocations from 4% to 7% of portfolios.
    
    Risks to Monitor:
    - Lithium supply chain concentration in China
    - Intermittency challenges for grid reliability
    - Used EV battery repurposing still unproven at scale
    """,
    
    "merger_announcement": """
    INDUSTRY CONSOLIDATION ACCELERATES: MEGA-MERGER ANNOUNCED
    
    In a landmark transaction signaling industry consolidation, Company A agreed
    to acquire Company B for $75 billion in an all-stock deal, creating a market leader.
    
    Deal Structure:
    - Purchase price: $75 billion (equivalent to $185 per share)
    - All-stock consideration: 1.25 shares of Buyer per Buyer share
    - Implied premium: 28% to Company B's 30-day volume-weighted average price
    - Deal expected to close Q3 2024 subject to regulatory approval
    
    Strategic Rationale:
    - Combines complementary product portfolios and customer bases
    - Estimated $2.5 billion in annual synergies by year 3
    - Enhanced competitive positioning against international rivals
    - Accelerated expansion into adjacent markets
    
    Financial Impact:
    - Accretive to EPS by year 2 post-merger
    - $1.8 billion cost savings through operational efficiency
    - $700 million revenue synergies from cross-selling
    
    Market Reception:
    Company A stock down 2% on dilution concerns
    Company B stock surged 25% reflecting deal premium
    Net result: $18 billion in shareholder value creation
    
    Regulatory Outlook:
    Antitrust review expected to take 12-15 months
    Some divestitures likely required in specific markets
    Management confident deal will close with minimal conditions
    """,
    
    "negative_macro": """
    MACROECONOMIC DATA DISAPPOINTS: RECESSION RISKS ELEVATED
    
    Disappointing economic data released this morning raises recession concerns,
    with unemployment ticking up and consumer spending showing unexpected weakness.
    
    Key Data Points:
    - Non-farm payrolls: +85,000 (vs. consensus +250,000)
    - Unemployment rate: 4.2% (vs. expectations of 3.9%)
    - ISM Manufacturing: 46.2 (contraction territory)
    - Consumer confidence index: 98.2 (down 8.5 points month-over-month)
    - Retail sales: -0.8% (worst performance in 7 months)
    
    Yield Curve Movements:
    - 10-year Treasury yield fell 35 basis points in shock selling
    - 2-10 year spread inverted further (recession indicator)
    - Markets now pricing 3 rate cuts by year-end
    
    Fed Response:
    Federal Reserve Chair signals potential policy shift at next meeting.
    FOMC members express growing concern about growth slowdown.
    Market expects Fed pivot from restrictive to neutral stance.
    
    Market Turbulence:
    - S&P 500 down 2.1% on economic weakness
    - Volatility index (VIX) spiked from 14 to 22
    - Flight to quality: Treasuries surged, equities sold
    - Credit spreads widened 60 basis points
    
    Consensus Revisions:
    Major forecasters revise 2024 GDP growth from 2.1% to 1.3%
    Recession probability jumped from 35% to 58% in consensus surveys
    PMI manufacturing likely to deteriorate further next month
    """
}
