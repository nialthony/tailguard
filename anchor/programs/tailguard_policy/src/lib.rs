use anchor_lang::prelude::*;

declare_id!("9EazfSmrTX5UbMmMnVs5pyqPD6fLniVnjEEFiFg56vwM");

pub const SECONDS_PER_DAY: i64 = 86_400;

/// Verdict encoding shared with TailGuard Python ForensicsEngine:
/// 0 = ALLOW, 1 = CAUTION, 2 = BLOCK
pub const VERDICT_ALLOW: u8 = 0;
pub const VERDICT_CAUTION: u8 = 1;
pub const VERDICT_BLOCK: u8 = 2;

#[program]
pub mod tailguard_policy {
    use super::*;

    /// Owner initializes their immutable onchain PolicyConfig PDA.
    pub fn initialize_policy(
        ctx: Context<InitializePolicy>,
        agent_signer: Pubkey,
        max_trade_usd_cents: u64,
        daily_spend_cap_cents: u64,
        min_liquidity_usd: u64,
        max_top10_bps: u16,
    ) -> Result<()> {
        require!(max_trade_usd_cents > 0, TailGuardError::InvalidThreshold);
        require!(
            daily_spend_cap_cents >= max_trade_usd_cents,
            TailGuardError::InvalidThreshold
        );
        require!(max_top10_bps <= 10_000, TailGuardError::InvalidThreshold);

        let clock = Clock::get()?;
        let policy = &mut ctx.accounts.policy;
        policy.owner = ctx.accounts.owner.key();
        policy.agent_signer = agent_signer;
        policy.max_trade_usd_cents = max_trade_usd_cents;
        policy.daily_spend_cap_cents = daily_spend_cap_cents;
        policy.daily_spent_cents = 0;
        policy.last_reset_day = clock.unix_timestamp / SECONDS_PER_DAY;
        policy.min_liquidity_usd = min_liquidity_usd;
        policy.max_top10_bps = max_top10_bps;
        policy.kill_switch = false;
        policy.total_audits = 0;
        policy.total_blocks = 0;
        policy.bump = ctx.bumps.policy;

        emit!(PolicyUpdatedEvent {
            owner: policy.owner,
            agent_signer: policy.agent_signer,
            max_trade_usd_cents: policy.max_trade_usd_cents,
            daily_spend_cap_cents: policy.daily_spend_cap_cents,
            min_liquidity_usd: policy.min_liquidity_usd,
            max_top10_bps: policy.max_top10_bps,
            kill_switch: policy.kill_switch,
        });
        Ok(())
    }

    /// Owner updates policy thresholds. Agent signer CANNOT call this.
    pub fn update_policy(
        ctx: Context<UpdatePolicy>,
        agent_signer: Pubkey,
        max_trade_usd_cents: u64,
        daily_spend_cap_cents: u64,
        min_liquidity_usd: u64,
        max_top10_bps: u16,
    ) -> Result<()> {
        require!(max_trade_usd_cents > 0, TailGuardError::InvalidThreshold);
        require!(
            daily_spend_cap_cents >= max_trade_usd_cents,
            TailGuardError::InvalidThreshold
        );
        require!(max_top10_bps <= 10_000, TailGuardError::InvalidThreshold);

        let policy = &mut ctx.accounts.policy;
        policy.agent_signer = agent_signer;
        policy.max_trade_usd_cents = max_trade_usd_cents;
        policy.daily_spend_cap_cents = daily_spend_cap_cents;
        policy.min_liquidity_usd = min_liquidity_usd;
        policy.max_top10_bps = max_top10_bps;

        emit!(PolicyUpdatedEvent {
            owner: policy.owner,
            agent_signer: policy.agent_signer,
            max_trade_usd_cents: policy.max_trade_usd_cents,
            daily_spend_cap_cents: policy.daily_spend_cap_cents,
            min_liquidity_usd: policy.min_liquidity_usd,
            max_top10_bps: policy.max_top10_bps,
            kill_switch: policy.kill_switch,
        });
        Ok(())
    }

    /// Owner emergency kill-switch immediately halts all agent executions onchain.
    pub fn set_kill_switch(ctx: Context<UpdatePolicy>, active: bool) -> Result<()> {
        let policy = &mut ctx.accounts.policy;
        policy.kill_switch = active;

        emit!(KillSwitchEvent {
            owner: policy.owner,
            active,
            timestamp: Clock::get()?.unix_timestamp,
        });
        Ok(())
    }

    /// Validates a proposed trade against onchain risk thresholds AND writes an immutable
    /// CoinGecko forensic AuditReceipt PDA. Fails atomically if any guard is breached.
    pub fn validate_and_record_execution(
        ctx: Context<RecordAuditReceipt>,
        dossier_hash: [u8; 32],
        token_mint: Pubkey,
        safety_score: u8,
        verdict: u8,
        observed_liquidity_usd: u64,
        observed_top10_bps: u16,
        trade_amount_cents: u64,
        is_defensive_hedge: bool,
    ) -> Result<()> {
        let clock = Clock::get()?;
        let policy = &mut ctx.accounts.policy;

        // Authorization: either owner or delegated agent_signer
        let caller = ctx.accounts.authority.key();
        require!(
            caller == policy.owner || caller == policy.agent_signer,
            TailGuardError::UnauthorizedAuthority
        );

        // 1. Emergency kill-switch blocks EVERYTHING
        require!(!policy.kill_switch, TailGuardError::KillSwitchActive);

        // Roll over daily spend window at UTC midnight
        let current_day = clock.unix_timestamp / SECONDS_PER_DAY;
        if current_day > policy.last_reset_day {
            policy.daily_spent_cents = 0;
            policy.last_reset_day = current_day;
        }

        // 2. Non-defensive entries must satisfy all CoinGecko + spend-cap guards
        if !is_defensive_hedge {
            require!(verdict != VERDICT_BLOCK, TailGuardError::ForensicBlockEnforced);
            require!(
                observed_liquidity_usd >= policy.min_liquidity_usd,
                TailGuardError::LiquidityTooLow
            );
            require!(
                observed_top10_bps <= policy.max_top10_bps,
                TailGuardError::HolderConcentrationTooHigh
            );
            require!(
                trade_amount_cents <= policy.max_trade_usd_cents,
                TailGuardError::MaxTradeExceeded
            );

            let new_daily_spent = policy
                .daily_spent_cents
                .checked_add(trade_amount_cents)
                .ok_or(TailGuardError::ArithmeticOverflow)?;
            require!(
                new_daily_spent <= policy.daily_spend_cap_cents,
                TailGuardError::DailyCapExceeded
            );
            policy.daily_spent_cents = new_daily_spent;
        }

        policy.total_audits = policy
            .total_audits
            .checked_add(1)
            .ok_or(TailGuardError::ArithmeticOverflow)?;

        let receipt = &mut ctx.accounts.receipt;
        receipt.policy = policy.key();
        receipt.token_mint = token_mint;
        receipt.dossier_hash = dossier_hash;
        receipt.safety_score = safety_score;
        receipt.verdict = verdict;
        receipt.observed_liquidity_usd = observed_liquidity_usd;
        receipt.observed_top10_bps = observed_top10_bps;
        receipt.trade_amount_cents = trade_amount_cents;
        receipt.approved = true;
        receipt.is_defensive_hedge = is_defensive_hedge;
        receipt.recorded_at = clock.unix_timestamp;
        receipt.bump = ctx.bumps.receipt;

        emit!(AuditRecordedEvent {
            policy: policy.key(),
            token_mint,
            dossier_hash,
            safety_score,
            verdict,
            trade_amount_cents,
            approved: true,
            recorded_at: receipt.recorded_at,
        });
        Ok(())
    }

    /// Logs a permanently verifiable BLOCKED forensic receipt onchain (no trade executed).
    pub fn log_blocked_audit(
        ctx: Context<RecordAuditReceipt>,
        dossier_hash: [u8; 32],
        token_mint: Pubkey,
        safety_score: u8,
        observed_liquidity_usd: u64,
        observed_top10_bps: u16,
        attempted_amount_cents: u64,
    ) -> Result<()> {
        let clock = Clock::get()?;
        let policy = &mut ctx.accounts.policy;

        let caller = ctx.accounts.authority.key();
        require!(
            caller == policy.owner || caller == policy.agent_signer,
            TailGuardError::UnauthorizedAuthority
        );

        policy.total_audits = policy
            .total_audits
            .checked_add(1)
            .ok_or(TailGuardError::ArithmeticOverflow)?;
        policy.total_blocks = policy
            .total_blocks
            .checked_add(1)
            .ok_or(TailGuardError::ArithmeticOverflow)?;

        let receipt = &mut ctx.accounts.receipt;
        receipt.policy = policy.key();
        receipt.token_mint = token_mint;
        receipt.dossier_hash = dossier_hash;
        receipt.safety_score = safety_score;
        receipt.verdict = VERDICT_BLOCK;
        receipt.observed_liquidity_usd = observed_liquidity_usd;
        receipt.observed_top10_bps = observed_top10_bps;
        receipt.trade_amount_cents = attempted_amount_cents;
        receipt.approved = false;
        receipt.is_defensive_hedge = false;
        receipt.recorded_at = clock.unix_timestamp;
        receipt.bump = ctx.bumps.receipt;

        emit!(AuditRecordedEvent {
            policy: policy.key(),
            token_mint,
            dossier_hash,
            safety_score,
            verdict: VERDICT_BLOCK,
            trade_amount_cents: attempted_amount_cents,
            approved: false,
            recorded_at: receipt.recorded_at,
        });
        Ok(())
    }
}

#[derive(Accounts)]
pub struct InitializePolicy<'info> {
    #[account(mut)]
    pub owner: Signer<'info>,
    #[account(
        init,
        payer = owner,
        space = 8 + PolicyConfig::INIT_SPACE,
        seeds = [b"policy", owner.key().as_ref()],
        bump
    )]
    pub policy: Account<'info, PolicyConfig>,
    pub system_program: Program<'info, System>,
}

#[derive(Accounts)]
pub struct UpdatePolicy<'info> {
    pub owner: Signer<'info>,
    #[account(
        mut,
        seeds = [b"policy", owner.key().as_ref()],
        bump = policy.bump,
        has_one = owner
    )]
    pub policy: Account<'info, PolicyConfig>,
}

#[derive(Accounts)]
#[instruction(dossier_hash: [u8; 32])]
pub struct RecordAuditReceipt<'info> {
    #[account(mut)]
    pub authority: Signer<'info>,
    #[account(
        mut,
        seeds = [b"policy", policy.owner.as_ref()],
        bump = policy.bump
    )]
    pub policy: Account<'info, PolicyConfig>,
    #[account(
        init,
        payer = authority,
        space = 8 + AuditReceipt::INIT_SPACE,
        seeds = [b"receipt", policy.key().as_ref(), &dossier_hash[..16]],
        bump
    )]
    pub receipt: Account<'info, AuditReceipt>,
    pub system_program: Program<'info, System>,
}

#[account]
#[derive(InitSpace)]
pub struct PolicyConfig {
    pub owner: Pubkey,
    pub agent_signer: Pubkey,
    pub max_trade_usd_cents: u64,
    pub daily_spend_cap_cents: u64,
    pub daily_spent_cents: u64,
    pub last_reset_day: i64,
    pub min_liquidity_usd: u64,
    pub max_top10_bps: u16,
    pub kill_switch: bool,
    pub total_audits: u64,
    pub total_blocks: u64,
    pub bump: u8,
}

#[account]
#[derive(InitSpace)]
pub struct AuditReceipt {
    pub policy: Pubkey,
    pub token_mint: Pubkey,
    pub dossier_hash: [u8; 32],
    pub safety_score: u8,
    pub verdict: u8,
    pub observed_liquidity_usd: u64,
    pub observed_top10_bps: u16,
    pub trade_amount_cents: u64,
    pub approved: bool,
    pub is_defensive_hedge: bool,
    pub recorded_at: i64,
    pub bump: u8,
}

#[event]
pub struct PolicyUpdatedEvent {
    pub owner: Pubkey,
    pub agent_signer: Pubkey,
    pub max_trade_usd_cents: u64,
    pub daily_spend_cap_cents: u64,
    pub min_liquidity_usd: u64,
    pub max_top10_bps: u16,
    pub kill_switch: bool,
}

#[event]
pub struct KillSwitchEvent {
    pub owner: Pubkey,
    pub active: bool,
    pub timestamp: i64,
}

#[event]
pub struct AuditRecordedEvent {
    pub policy: Pubkey,
    pub token_mint: Pubkey,
    pub dossier_hash: [u8; 32],
    pub safety_score: u8,
    pub verdict: u8,
    pub trade_amount_cents: u64,
    pub approved: bool,
    pub recorded_at: i64,
}

#[error_code]
pub enum TailGuardError {
    #[msg("Invalid policy threshold configuration.")]
    InvalidThreshold,
    #[msg("Signer is neither the policy owner nor the authorized agent signer.")]
    UnauthorizedAuthority,
    #[msg("Emergency kill-switch is active; all trade executions are halted.")]
    KillSwitchActive,
    #[msg("CoinGecko forensics verdict is BLOCK; execution rejected onchain.")]
    ForensicBlockEnforced,
    #[msg("Observed pool liquidity is below the onchain policy minimum.")]
    LiquidityTooLow,
    #[msg("Observed top-10 non-LP holder concentration exceeds the onchain policy cap.")]
    HolderConcentrationTooHigh,
    #[msg("Trade amount exceeds the onchain per-trade cap.")]
    MaxTradeExceeded,
    #[msg("Trade would breach the onchain 24-hour cumulative spend cap.")]
    DailyCapExceeded,
    #[msg("Arithmetic overflow while updating spend counters.")]
    ArithmeticOverflow,
}

