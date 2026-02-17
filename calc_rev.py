# Year 5 Monthly Revenue

# Your Brand (20 channels)
brand_monthly = 470000

# Agency (150 creators, your 50%)
# Average revenue per creator: $3,750/month (from earlier)
agency_creators = 150
agency_per_creator = 3750
agency_monthly = agency_creators * agency_per_creator

# v2 SaaS
v2_users = 205000
v2_conversion = 0.10  # 10% convert to paid
v2_price = 19
v2_monthly = v2_users * v2_conversion * v2_price

# v3 SaaS
v3_agencies = 365
v3_base_price = 500  # for 20 accounts
v3_extra_accounts = 30  # average extra per agency
v3_price_per_account = 15
v3_monthly = v3_agencies * (v3_base_price + (v3_extra_accounts * v3_price_per_account))

print("=== YEAR 5 MONTHLY REVENUE ===")
print(f"Your Brand:       ${brand_monthly:,}")
print(f"Agency (150):     ${agency_monthly:,}")
print(f"v2 ({v2_users:,} users): ${v2_monthly:,}")
print(f"v3 ({v3_agencies} agencies): ${v3_monthly:,}")
print("=" * 40)
total = brand_monthly + agency_monthly + v2_monthly + v3_monthly
print(f"TOTAL:           ${total:,}")
