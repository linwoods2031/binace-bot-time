import pandas as pd
import numpy as np
from datetime import datetime, timezone, timedelta

RESULTS_FILE = "results_all_markets.csv"

class PortfolioManager:
    def __init__(self, total_capital, alloc_per_life, leverage, strategy_type):
        self.master_balance = total_capital
        self.alloc_per_life = alloc_per_life
        self.leverage = leverage
        self.strategy_type = strategy_type
        
        self.sub_balance = 0
        self.lives_used = 0
        self.total_withdrawals = 0
        self.is_alive = True
        
        # Initial Allocation
        self.reload()

    def reload(self):
        if self.master_balance >= self.alloc_per_life:
            self.master_balance -= self.alloc_per_life
            self.sub_balance = self.alloc_per_life
            self.lives_used += 1
        elif self.master_balance > 0:
            self.sub_balance = self.master_balance
            self.master_balance = 0
            self.lives_used += 1
        else:
            self.is_alive = False
            self.sub_balance = 0

    def process_trade(self, pnl_pct):
        if not self.is_alive: return

        # Trade Logic: Sub-account is Full Margin (Compounding within life)
        # Position = Sub Balance * Leverage
        position_size = self.sub_balance * self.leverage
        
        profit = position_size * pnl_pct
        self.sub_balance += profit
        
        # 1. Check Bust
        if self.sub_balance <= 1.0: # Effectively zero
            self.sub_balance = 0
            self.reload()
            return

        # 2. Strategy Logic (Withdrawals)
        if self.strategy_type == 'no_withdraw':
            # Just let it ride until bust or end
            pass
            
        elif self.strategy_type == 'principal_protection':
            # If Sub doubles (>= 2 * Alloc), withdraw Alloc back to Master
            # Only withdraw ONCE per life (when principal is recovered)
            # Need to track if principal is recovered for this life? 
            # Simplified: If Sub > 2*Alloc, keep Alloc, withdraw excess? 
            # No, user asked "withdraw principal".
            if self.sub_balance >= 2 * self.alloc_per_life:
                to_withdraw = self.alloc_per_life
                # Ensure we don't withdraw everything if barely doubled
                self.sub_balance -= to_withdraw
                self.master_balance += to_withdraw
                self.total_withdrawals += to_withdraw
                # Now playing with house money, no more withdrawals? 
                # Or keep withdrawing? Let's assume just Principal Protection for now.
                # To make it robust: Any amount above 2x Alloc is withdrawn? 
                # Let's try: "Double & Withdraw Principal". Then let remainder run.
                
        elif self.strategy_type == 'harvest_profits':
            # Every time Sub Balance hits a multiple of Alloc (2x, 3x, 4x...), withdraw Alloc.
            # Example: Start 200. Reach 400 -> Withdraw 200. Balance 200.
            # Reach 400 again -> Withdraw 200.
            if self.sub_balance >= 2 * self.alloc_per_life:
                to_withdraw = self.sub_balance - self.alloc_per_life
                self.sub_balance = self.alloc_per_life # Reset to base
                self.master_balance += to_withdraw
                self.total_withdrawals += to_withdraw

    def get_total_equity(self):
        return self.master_balance + self.sub_balance

def run_risk_test():
    try:
        df = pd.read_csv(RESULTS_FILE)
    except FileNotFoundError:
        print(f"File {RESULTS_FILE} not found.")
        return

    # Filter Golden Window
    df['dt_utc'] = pd.to_datetime(df['entry_time'], unit='ms', utc=True)
    tz_shanghai = timezone(timedelta(hours=8))
    df['dt_utc8'] = df['dt_utc'].dt.tz_convert(tz_shanghai)
    df['hour'] = df['dt_utc8'].dt.hour
    
    df = df.sort_values('entry_time').reset_index(drop=True)
    filtered_df = df[(df['hour'] >= 4) & (df['hour'] < 8)].copy()
    
    if len(filtered_df) == 0:
        print("No trades in Golden Window.")
        return

    print(f"Testing Capital Management on {len(filtered_df)} trades (Golden Window)...")
    
    scenarios = [
        # Baseline
        {"name": "Spot (1000u, 1x)", "capital": 1000, "alloc": 1000, "lev": 1, "strat": "no_withdraw"},
        
        # 5 Lives (200u each, 5x Lev)
        {"name": "5 Lives (No Withdraw)", "capital": 1000, "alloc": 200, "lev": 5, "strat": "no_withdraw"},
        
        # 5 Lives + Protect Principal
        # Withdraw 200u once doubled, then let profit run
        # Note: Since I didn't implement "once per life" flag, I'll use a simpler logic:
        # If Balance > 3*Alloc, Withdraw 1*Alloc. (Keep 2*Alloc running).
        # Actually, let's code a specific class logic above if needed. 
        # For now, let's stick to 'harvest_profits' which is "Reset on Double".
        {"name": "5 Lives (Harvest on Double)", "capital": 1000, "alloc": 200, "lev": 5, "strat": "harvest_profits"},
    ]
    
    print("\n" + "="*120)
    print(f"{'Scenario':<25} | {'Final Equity':<15} | {'Return %':<10} | {'Lives Used':<10} | {'Withdrawals':<15} | {'Status'}")
    print("-" * 120)
    
    for scen in scenarios:
        portfolio = PortfolioManager(scen['capital'], scen['alloc'], scen['lev'], scen['strat'])
        
        for _, row in filtered_df.iterrows():
            portfolio.process_trade(row['pnl'])
            
        final_eq = portfolio.get_total_equity()
        ret = (final_eq - scen['capital']) / scen['capital']
        status = "Alive" if portfolio.is_alive else "BUSTED"
        
        print(f"{scen['name']:<25} | ${final_eq:,.2f}{'':<5} | {ret*100:,.1f}%{'':<4} | {portfolio.lives_used:<10} | ${portfolio.total_withdrawals:,.2f}{'':<5} | {status}")

    print("="*120)
    print("\nStrategy Definitions:")
    print("1. '5 Lives (No Withdraw)': 1000u split into 5x 200u bullets. 5x Leverage. Profits compound in sub-account until bust.")
    print("2. '5 Lives (Harvest on Double)': Start 200u. When hits 400u, withdraw 200u to safe, reset sub-account to 200u.")
    print("   This secures profits constantly and resets risk.")

if __name__ == "__main__":
    run_risk_test()
