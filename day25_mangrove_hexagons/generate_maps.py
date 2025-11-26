#!/usr/bin/env python3
"""
Day 25: Hexagons - Global Mangrove Watch H3 Visualization
Standalone script to generate HTML maps using PyDeck H3HexagonLayer.

This script processes Global Mangrove Watch shapefiles and creates:
1. day25-mangrove-hexagons.html - Global mangrove distribution in H3 hexagons
2. day25-mangrove-change.html - Temporal change visualization (1996-2020)

Usage:
    conda activate mappy25
    python generate_maps.py

Requirements:
    conda activate mappy25
    # Or: pip install -r requirements.txt
"""

import os
from pathlib import Path

import duckdb
import h3
import numpy as np
import pandas as pd
import pydeck as pdk

# Suppress warnings
import warnings
warnings.filterwarnings('ignore')


# =============================================================================
# Configuration
# =============================================================================

# Data paths
DATA_DIR = Path(__file__).parent / "01_GMW_001_GlobalMangroveWatch" / "01_Data" / "gmw_v3"

# Years to process (temporal story: baseline, midpoint, recent)
YEARS = [1996, 2010, 2020]

# H3 resolution (4 = ~1,770 km² cells, good for global view)
H3_RESOLUTION = 4

# Color scheme - mangrove green gradient
MANGROVE_COLORS = {
    'low': [26, 94, 26],       # #1a5e1a - dark green
    'mid': [76, 175, 80],      # #4caf50 - medium green
    'high': [139, 195, 74],    # #8bc34a - light green
}

# Change colors
CHANGE_COLORS = {
    'loss': [231, 76, 60],     # Red
    'gain': [46, 204, 113],    # Green
    'stable': [149, 165, 166], # Gray
}


# =============================================================================
# Directory Setup
# =============================================================================

def setup_output_dir():
    """Create outputs directory if it doesn't exist."""
    output_dir = Path(__file__).parent / "outputs"
    output_dir.mkdir(exist_ok=True)
    return output_dir


# =============================================================================
# DuckDB Spatial Data Loading
# =============================================================================

def initialize_duckdb():
    """Initialize DuckDB with spatial extension."""
    print("Initializing DuckDB with spatial extension...")
    con = duckdb.connect(':memory:')
    con.install_extension('spatial')
    con.load_extension('spatial')
    print(f"✓ DuckDB {duckdb.__version__} initialized with spatial extension")
    return con


def load_shapefile_with_duckdb(con, shapefile_path):
    """
    Use DuckDB spatial to load large shapefiles efficiently.
    Extracts polygon centroids and area in a single query.
    
    Args:
        con: DuckDB connection
        shapefile_path: Path to shapefile
        
    Returns:
        DataFrame with lng, lat, area_m2 columns
    """
    print(f"  Loading: {shapefile_path.name}...")
    
    # Use ST_Area_Spheroid for proper geodetic area calculation in m²
    query = f"""
    SELECT 
        ST_X(ST_Centroid(geom)) as lng, 
        ST_Y(ST_Centroid(geom)) as lat,
        ST_Area_Spheroid(geom) as area_m2
    FROM ST_Read('{shapefile_path}')
    WHERE geom IS NOT NULL
    """
    
    df = con.execute(query).fetchdf()
    print(f"  ✓ Loaded {len(df):,} polygons")
    return df


def load_year_data(con, year):
    """Load mangrove data for a specific year."""
    shapefile_path = DATA_DIR / f"gmw_v3_{year}_vec.shp"
    
    if not shapefile_path.exists():
        print(f"  ⚠️ Shapefile not found: {shapefile_path}")
        return None
    
    return load_shapefile_with_duckdb(con, shapefile_path)


# =============================================================================
# H3 Hexagonal Aggregation
# =============================================================================

def aggregate_to_h3(df, resolution=H3_RESOLUTION):
    """
    Convert point data to H3 hexagons and aggregate area.
    
    Args:
        df: DataFrame with lat, lng, area_m2 columns
        resolution: H3 resolution (default 4)
        
    Returns:
        DataFrame with h3_id and total_area_km2
    """
    print(f"  Aggregating to H3 resolution {resolution}...")
    
    def lat_lng_to_h3(row):
        try:
            return h3.latlng_to_cell(row['lat'], row['lng'], resolution)
        except:
            return None
    
    df['h3_id'] = df.apply(lat_lng_to_h3, axis=1)
    df = df.dropna(subset=['h3_id'])
    
    # Aggregate by hexagon
    aggregated = df.groupby('h3_id').agg({
        'area_m2': 'sum',
        'lat': 'mean',
        'lng': 'mean'
    }).reset_index()
    
    # Convert to km²
    aggregated['total_area_km2'] = aggregated['area_m2'] / 1_000_000
    aggregated = aggregated.drop(columns=['area_m2'])
    
    print(f"  ✓ Aggregated into {len(aggregated):,} H3 hexagons")
    return aggregated


# =============================================================================
# Color Mapping
# =============================================================================

def get_mangrove_color(normalized_value):
    """
    Get color for mangrove density (green gradient).
    
    Args:
        normalized_value: 0-1 normalized density value
        
    Returns:
        RGBA color list
    """
    # Interpolate between low and high green
    low = np.array(MANGROVE_COLORS['low'])
    high = np.array(MANGROVE_COLORS['high'])
    
    color = low + (high - low) * normalized_value
    return [int(c) for c in color] + [200]  # Add alpha


def get_change_color(change_km2):
    """
    Get color for change visualization based on absolute area change.
    
    Args:
        change_km2: Area change in km² (negative = loss, positive = gain)
        
    Returns:
        RGBA color list
    """
    # Use absolute thresholds in km² (0.5 km² threshold for significance)
    if change_km2 < -0.5:
        return CHANGE_COLORS['loss'] + [200]
    elif change_km2 > 0.5:
        return CHANGE_COLORS['gain'] + [200]
    else:
        return CHANGE_COLORS['stable'] + [150]


def apply_color_scale(df, value_column='total_area_km2'):
    """Apply normalized color scale to dataframe."""
    df = df.copy()
    
    # Log-scale normalization for better distribution
    df['log_value'] = np.log1p(df[value_column])
    p5 = df['log_value'].quantile(0.05)
    p95 = df['log_value'].quantile(0.95)
    df['normalized'] = ((df['log_value'] - p5) / (p95 - p5)).clip(0, 1)
    
    # Apply color
    df['color'] = df['normalized'].apply(get_mangrove_color)
    
    # Format area for tooltip display - show "< 0.1" for very small values
    def format_area(x):
        if x < 0.1:
            return "< 0.1"
        else:
            return f"{x:,.1f}"
    
    df['area_display'] = df[value_column].apply(format_area)
    
    return df


# =============================================================================
# PyDeck Map Creation
# =============================================================================

def create_mangrove_hexagon_map(hex_data, year, output_dir):
    """
    Create the global mangrove hexagon map.
    
    Args:
        hex_data: DataFrame with h3_id, total_area_km2, color
        year: Year of the data
        output_dir: Output directory path
    """
    print(f"\nCreating mangrove hexagon map for {year}...")
    
    # Apply color scale
    hex_data = apply_color_scale(hex_data.copy())
    
    # Calculate elevation scale for 3D effect
    max_area = hex_data['total_area_km2'].max()
    hex_data['elevation'] = (hex_data['total_area_km2'] / max_area) * 50000
    
    # Create H3 Hexagon Layer
    layer = pdk.Layer(
        'H3HexagonLayer',
        data=hex_data,
        get_hexagon='h3_id',
        get_fill_color='color',
        get_elevation='elevation',
        extruded=True,
        elevation_scale=50,
        pickable=True,
        auto_highlight=True,
        opacity=0.8,
    )
    
    # View state centered on mangrove hotspots (tropical regions)
    view_state = pdk.ViewState(
        latitude=0,
        longitude=110,  # Center on Indonesia/SE Asia - major mangrove region
        zoom=2,
        pitch=45,
        bearing=0,
    )
    
    # Create deck - use area_display for properly formatted tooltip
    deck = pdk.Deck(
        layers=[layer],
        initial_view_state=view_state,
        tooltip={
            'html': '<b>Mangrove Area</b><br/>Area: {area_display} km²',
            'style': {
                'backgroundColor': '#1a5e1a',
                'color': 'white',
                'fontSize': '12px',
                'padding': '10px',
                'borderRadius': '5px'
            }
        },
        map_style='https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json',
    )
    
    output_path = output_dir / 'day25-mangrove-hexagons.html'
    deck.to_html(str(output_path), open_browser=False)
    
    # Add custom legend and title
    add_legend_to_html(output_path, year, len(hex_data), hex_data['total_area_km2'].sum())
    
    file_size = output_path.stat().st_size / 1024
    print(f"✓ Saved mangrove hexagon map to {output_path} ({file_size:.1f} KB)")
    
    return output_path


def create_change_map(hex_data_old, hex_data_new, year_old, year_new, output_dir):
    """
    Create temporal change visualization comparing two years.
    
    Args:
        hex_data_old: DataFrame for earlier year
        hex_data_new: DataFrame for later year
        year_old, year_new: Years being compared
        output_dir: Output directory path
    """
    print(f"\nCreating change map ({year_old} → {year_new})...")
    
    # Merge datasets on h3_id
    merged = pd.merge(
        hex_data_old[['h3_id', 'total_area_km2', 'lat', 'lng']],
        hex_data_new[['h3_id', 'total_area_km2']],
        on='h3_id',
        how='outer',
        suffixes=('_old', '_new')
    )
    
    # Fill NaN with 0 (hexagons that only exist in one year)
    merged['total_area_km2_old'] = merged['total_area_km2_old'].fillna(0)
    merged['total_area_km2_new'] = merged['total_area_km2_new'].fillna(0)
    
    # Calculate change
    merged['change_km2'] = merged['total_area_km2_new'] - merged['total_area_km2_old']
    merged['change_pct'] = np.where(
        merged['total_area_km2_old'] > 0,
        (merged['change_km2'] / merged['total_area_km2_old']) * 100,
        np.where(merged['total_area_km2_new'] > 0, 100, 0)
    )
    
    # Fill missing coordinates from either dataset
    merged['lat'] = merged['lat'].fillna(
        merged['h3_id'].apply(lambda x: h3.cell_to_latlng(x)[0] if pd.notna(x) else None)
    )
    merged['lng'] = merged['lng'].fillna(
        merged['h3_id'].apply(lambda x: h3.cell_to_latlng(x)[1] if pd.notna(x) else None)
    )
    
    # Apply change colors based on absolute km² change (not normalized percentage)
    merged['color'] = merged['change_km2'].apply(get_change_color)
    
    # Elevation based on absolute change magnitude
    merged['elevation'] = np.abs(merged['change_km2']) * 100
    
    # Format values for tooltip display - show "< 0.1" for very small values
    def format_area(x):
        if x < 0.1:
            return "< 0.1"
        else:
            return f"{x:,.1f}"
    
    def format_change(x):
        if abs(x) < 0.1:
            return "~0"
        else:
            return f"{x:+,.1f}"
    
    merged['old_display'] = merged['total_area_km2_old'].apply(format_area)
    merged['new_display'] = merged['total_area_km2_new'].apply(format_area)
    merged['change_display'] = merged['change_km2'].apply(format_change)
    
    # Filter out hexagons with no data
    merged = merged.dropna(subset=['h3_id'])
    
    # Create H3 Hexagon Layer
    layer = pdk.Layer(
        'H3HexagonLayer',
        data=merged,
        get_hexagon='h3_id',
        get_fill_color='color',
        get_elevation='elevation',
        extruded=True,
        elevation_scale=50,
        pickable=True,
        auto_highlight=True,
        opacity=0.8,
    )
    
    # View state
    view_state = pdk.ViewState(
        latitude=0,
        longitude=110,
        zoom=2,
        pitch=45,
        bearing=0,
    )
    
    # Create deck - use formatted display columns for tooltip
    deck = pdk.Deck(
        layers=[layer],
        initial_view_state=view_state,
        tooltip={
            'html': f'''<b>Mangrove Change</b><br/>
                       {year_old}: {{old_display}} km²<br/>
                       {year_new}: {{new_display}} km²<br/>
                       Change: {{change_display}} km²''',
            'style': {
                'backgroundColor': '#2c3e50',
                'color': 'white',
                'fontSize': '12px',
                'padding': '10px',
                'borderRadius': '5px'
            }
        },
        map_style='https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json',
    )
    
    output_path = output_dir / 'day25-mangrove-change.html'
    deck.to_html(str(output_path), open_browser=False)
    
    # Add custom legend
    add_change_legend_to_html(output_path, year_old, year_new, merged)
    
    file_size = output_path.stat().st_size / 1024
    print(f"✓ Saved change map to {output_path} ({file_size:.1f} KB)")
    
    return output_path


# =============================================================================
# HTML Legend Injection
# =============================================================================

def add_legend_to_html(html_path, year, num_hexagons, total_area):
    """Add custom legend to the HTML file."""
    with open(html_path, 'r', encoding='utf-8') as f:
        html_content = f.read()
    
    legend_html = f'''
<div style="position: fixed; bottom: 20px; right: 20px; width: 280px; 
            background-color: rgba(0,0,0,0.85); border: 2px solid #1a5e1a; z-index: 9999; 
            font-size: 12px; padding: 15px; border-radius: 10px; 
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif;
            color: white;">
    <div style="font-size: 16px; font-weight: bold; margin-bottom: 10px; color: #8bc34a;">
        Global Mangrove Distribution
    </div>
    <div style="font-size: 11px; color: #aaa; margin-bottom: 12px;">
        Year: {year} | H3 Resolution 4
    </div>
    <div style="margin-bottom: 10px;">
        <div style="font-weight: bold; margin-bottom: 5px;">Mangrove Density</div>
        <div style="height: 15px; width: 100%; background: linear-gradient(to right, #1a5e1a, #4caf50, #8bc34a); 
            border-radius: 3px; margin-bottom: 5px;"></div>
        <div style="display: flex; justify-content: space-between; font-size: 10px; color: #888;">
            <span>Low</span>
            <span>High</span>
        </div>
    </div>
    <div style="border-top: 1px solid #444; padding-top: 10px; margin-top: 10px;">
        <div style="font-size: 10px; color: #888;">
            <div>Hexagons: {num_hexagons:,}</div>
            <div>Total Area: {total_area:,.0f} km²</div>
            <div style="margin-top: 8px;">
                Data: <a href="https://www.globalmangrovewatch.org/" target="_blank" style="color: #8bc34a; text-decoration: none;">Global Mangrove Watch v3</a>
            </div>
            <div style="margin-top: 4px;">
                <a href="https://mybinder.org/v2/gh/kdmonroe/30daymapchallenge_2025/main?urlpath=lab%2Ftree%2Fday25_mangrove_hexagons%2Fday25_mangrove_hexagons.ipynb" target="_blank" style="color: #8bc34a; text-decoration: none;">Day 25</a> • <a href="https://30daymapchallenge.com/" target="_blank" style="color: #8bc34a; text-decoration: none;">#30DayMapChallenge 2025</a>
            </div>
        </div>
    </div>
</div>

<div style="position: fixed; top: 20px; left: 20px; 
            background-color: rgba(0,0,0,0.85); border: 2px solid #1a5e1a; z-index: 9999; 
            font-size: 14px; padding: 15px 20px; border-radius: 10px; 
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif;
            color: white;">
    <div style="font-size: 18px; font-weight: bold; color: #8bc34a;">
        🌿 Mangrove Hexagons
    </div>
    <div style="font-size: 12px; color: #aaa; margin-top: 5px;">
        Global Mangrove Watch {year} • H3 Aggregation
    </div>
</div>
'''
    
    if '</body>' in html_content:
        html_content = html_content.replace('</body>', legend_html + '</body>')
    
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(html_content)


def add_change_legend_to_html(html_path, year_old, year_new, merged_data):
    """Add change-specific legend to the HTML file."""
    with open(html_path, 'r', encoding='utf-8') as f:
        html_content = f.read()
    
    # Calculate statistics
    total_loss = merged_data[merged_data['change_km2'] < 0]['change_km2'].sum()
    total_gain = merged_data[merged_data['change_km2'] > 0]['change_km2'].sum()
    net_change = total_gain + total_loss
    
    legend_html = f'''
<div style="position: fixed; bottom: 20px; right: 20px; width: 280px; 
            background-color: rgba(0,0,0,0.85); border: 2px solid #2c3e50; z-index: 9999; 
            font-size: 12px; padding: 15px; border-radius: 10px; 
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif;
            color: white;">
    <div style="font-size: 16px; font-weight: bold; margin-bottom: 10px; color: #3498db;">
        Mangrove Change {year_old}–{year_new}
    </div>
    <div style="margin-bottom: 15px;">
        <div style="display: flex; align-items: center; margin-bottom: 8px;">
            <div style="width: 20px; height: 20px; background: rgb(231, 76, 60); border-radius: 3px; margin-right: 10px;"></div>
            <span>Loss (decreased area)</span>
        </div>
        <div style="display: flex; align-items: center; margin-bottom: 8px;">
            <div style="width: 20px; height: 20px; background: rgb(149, 165, 166); border-radius: 3px; margin-right: 10px;"></div>
            <span>Stable (minimal change)</span>
        </div>
        <div style="display: flex; align-items: center;">
            <div style="width: 20px; height: 20px; background: rgb(46, 204, 113); border-radius: 3px; margin-right: 10px;"></div>
            <span>Gain (increased area)</span>
        </div>
    </div>
    <div style="border-top: 1px solid #444; padding-top: 10px;">
        <div style="font-size: 11px; color: #888;">
            <div style="color: #e74c3c;">Loss: {total_loss:,.0f} km²</div>
            <div style="color: #2ecc71;">Gain: {total_gain:,.0f} km²</div>
            <div style="color: {'#2ecc71' if net_change > 0 else '#e74c3c'}; font-weight: bold;">
                Net: {net_change:+,.0f} km²
            </div>
            <div style="margin-top: 8px; color: #666;">
                Data: <a href="https://www.globalmangrovewatch.org/" target="_blank" style="color: #3498db; text-decoration: none;">Global Mangrove Watch v3</a>
            </div>
            <div style="margin-top: 4px; color: #666;">
                <a href="https://mybinder.org/v2/gh/kdmonroe/30daymapchallenge_2025/main?urlpath=lab%2Ftree%2Fday25_mangrove_hexagons%2Fday25_mangrove_hexagons.ipynb" target="_blank" style="color: #3498db; text-decoration: none;">Day 25</a> • <a href="https://30daymapchallenge.com/" target="_blank" style="color: #3498db; text-decoration: none;">#30DayMapChallenge 2025</a>
            </div>
        </div>
    </div>
</div>

<div style="position: fixed; top: 20px; left: 20px; 
            background-color: rgba(0,0,0,0.85); border: 2px solid #2c3e50; z-index: 9999; 
            font-size: 14px; padding: 15px 20px; border-radius: 10px; 
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif;
            color: white;">
    <div style="font-size: 18px; font-weight: bold; color: #3498db;">
        🌿 Mangrove Change Analysis
    </div>
    <div style="font-size: 12px; color: #aaa; margin-top: 5px;">
        Comparing {year_old} to {year_new} • H3 Aggregation
    </div>
</div>
'''
    
    if '</body>' in html_content:
        html_content = html_content.replace('</body>', legend_html + '</body>')
    
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(html_content)


# =============================================================================
# Statistics
# =============================================================================

def print_statistics(all_data):
    """Print summary statistics for all years."""
    print("\n" + "="*70)
    print("GLOBAL MANGROVE STATISTICS")
    print("="*70)
    
    for year, data in all_data.items():
        total_area = data['total_area_km2'].sum()
        num_hexagons = len(data)
        max_hex = data['total_area_km2'].max()
        avg_hex = data['total_area_km2'].mean()
        
        print(f"\n{year}:")
        print(f"  Total mangrove area: {total_area:,.0f} km²")
        print(f"  Number of hexagons:  {num_hexagons:,}")
        print(f"  Max hexagon area:    {max_hex:,.1f} km²")
        print(f"  Avg hexagon area:    {avg_hex:,.1f} km²")
    
    # Calculate change if multiple years
    if len(all_data) >= 2:
        years = sorted(all_data.keys())
        oldest = years[0]
        newest = years[-1]
        
        old_total = all_data[oldest]['total_area_km2'].sum()
        new_total = all_data[newest]['total_area_km2'].sum()
        change = new_total - old_total
        change_pct = (change / old_total) * 100
        
        print(f"\nChange {oldest}→{newest}:")
        print(f"  Net change: {change:+,.0f} km² ({change_pct:+.1f}%)")


# =============================================================================
# Main Entry Point
# =============================================================================

def main():
    """Main entry point."""
    print("="*70)
    print("Day 25: Hexagons - Global Mangrove Watch Visualization")
    print("Generating HTML maps with PyDeck H3HexagonLayer...")
    print("="*70)
    
    output_dir = setup_output_dir()
    con = initialize_duckdb()
    
    # Store all year data
    all_hex_data = {}
    
    # Process each year
    print("\n" + "-"*70)
    print("LOADING AND PROCESSING MANGROVE DATA")
    print("-"*70)
    
    for year in YEARS:
        print(f"\nProcessing {year}...")
        
        # Load shapefile
        raw_data = load_year_data(con, year)
        
        if raw_data is None or len(raw_data) == 0:
            print(f"  ⚠️ No data for {year}, skipping...")
            continue
        
        # Aggregate to H3 hexagons
        hex_data = aggregate_to_h3(raw_data)
        all_hex_data[year] = hex_data
    
    if not all_hex_data:
        print("\n⚠️ No data loaded. Check shapefile paths.")
        return
    
    # Print statistics
    print_statistics(all_hex_data)
    
    # Create visualizations
    print("\n" + "-"*70)
    print("CREATING VISUALIZATIONS")
    print("-"*70)
    
    # Map 1: Most recent year hexagon map
    latest_year = max(all_hex_data.keys())
    create_mangrove_hexagon_map(all_hex_data[latest_year], latest_year, output_dir)
    
    # Map 2: Change map (oldest vs newest)
    if len(all_hex_data) >= 2:
        years = sorted(all_hex_data.keys())
        create_change_map(
            all_hex_data[years[0]], 
            all_hex_data[years[-1]], 
            years[0], 
            years[-1], 
            output_dir
        )
    
    print("\n" + "="*70)
    print("✓ Day 25 map generation complete!")
    print("="*70)
    print(f"\nOutput files:")
    for f in output_dir.glob("day25-*.html"):
        print(f"  • {f}")


if __name__ == '__main__':
    main()

