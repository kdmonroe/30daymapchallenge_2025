#!/usr/bin/env python3
"""
Day 17: A New Tool - PyDeck + DuckDB Spatial Visualization
Standalone script to generate HTML maps using PyDeck (standalone-compatible).

This script produces truly standalone HTML files that work without Jupyter.

Usage:
    python generate_maps_pydeck.py

Requirements:
    pip install pydeck duckdb pandas numpy geopandas requests h3
"""

import os
from pathlib import Path

import duckdb
import geopandas as gpd
import h3
import numpy as np
import pandas as pd
import pydeck as pdk
import requests
from shapely.geometry import Point

# Suppress warnings
import warnings
warnings.filterwarnings('ignore')


def setup_output_dir():
    """Create outputs directory if it doesn't exist."""
    output_dir = Path(__file__).parent / "outputs"
    output_dir.mkdir(exist_ok=True)
    return output_dir


def initialize_duckdb():
    """Initialize DuckDB with spatial extension."""
    print("Initializing DuckDB with spatial extension...")
    con = duckdb.connect(':memory:')
    con.install_extension('spatial')
    con.load_extension('spatial')
    con.install_extension('httpfs')
    con.load_extension('httpfs')
    print(f"✓ DuckDB {duckdb.__version__} initialized with spatial extension")
    return con


def load_populated_places():
    """Load Natural Earth populated places data."""
    print("\nFetching Natural Earth Populated Places data...")
    json_url = 'https://raw.githubusercontent.com/martynafford/natural-earth-geojson/master/10m/cultural/ne_10m_populated_places.json'
    
    response = requests.get(json_url, timeout=30)
    response.raise_for_status()
    data = response.json()
    
    if 'features' in data:
        features = data['features']
        rows = []
        for feature in features:
            props = feature['properties']
            coords = feature['geometry']['coordinates']
            props['geometry'] = Point(coords[0], coords[1])
            rows.append(props)
        gdf_places = gpd.GeoDataFrame(rows, crs='EPSG:4326')
    else:
        df = pd.DataFrame(data)
        geometry = [Point(xy) for xy in zip(df['longitude'], df['latitude'])]
        gdf_places = gpd.GeoDataFrame(df, geometry=geometry, crs='EPSG:4326')
    
    print(f"✓ Loaded {len(gdf_places)} populated places")
    return gdf_places


def prepare_places_data(gdf_places):
    """Clean and prepare places data."""
    places = gdf_places[['NAME', 'POP_MAX', 'SOV0NAME', 'geometry']].copy()
    places.columns = ['name', 'population', 'country', 'geometry']
    places['latitude'] = places.geometry.y
    places['longitude'] = places.geometry.x
    places['population'] = places['population'].fillna(places['population'].median())
    places_df = places.drop(columns=['geometry']).copy()
    print(f"✓ Prepared {len(places_df)} populated places")
    return places_df


def create_duckdb_table(con, places_df):
    """Create DuckDB table from places data."""
    con.register('places_df_view', places_df)
    con.execute("""
        CREATE OR REPLACE TABLE places AS
        SELECT * FROM places_df_view
    """)
    print("✓ Created 'places' table in DuckDB")
    return con


def get_visualization_data(con):
    """Query data for visualization."""
    query_viz = """
    SELECT 
        name,
        country,
        population,
        latitude,
        longitude,
        CASE 
            WHEN population > 10000000 THEN 'Megacity'
            WHEN population > 1000000 THEN 'Large City'
            WHEN population > 100000 THEN 'Medium City'
            ELSE 'Small City'
        END as category
    FROM places
    WHERE population > 0 AND latitude IS NOT NULL AND longitude IS NOT NULL
    ORDER BY population DESC
    """
    viz_data = con.execute(query_viz).fetchdf()
    print(f"✓ Prepared {len(viz_data)} places for visualization")
    return viz_data


def create_demographic_map_pydeck(viz_data, output_dir):
    """Create the demographic map with PyDeck ScatterplotLayer."""
    print("\nCreating demographic map (PyDeck ScatterplotLayer)...")
    
    # Define color scheme based on category (RGBA)
    category_color_map = {
        'Megacity': [231, 76, 60, 200],      # Red
        'Large City': [243, 156, 18, 200],   # Orange
        'Medium City': [52, 152, 219, 200],  # Blue
        'Small City': [149, 165, 166, 180]   # Gray
    }
    
    viz_data['color'] = viz_data['category'].map(category_color_map)
    
    # Log-scale radius for better visualization
    viz_data['radius'] = 5000 + (np.log(viz_data['population']) / np.log(viz_data['population'].max())) * 100000
    
    # Create PyDeck layer
    layer = pdk.Layer(
        'ScatterplotLayer',
        data=viz_data,
        get_position=['longitude', 'latitude'],
        get_fill_color='color',
        get_radius='radius',
        radius_min_pixels=2,
        radius_max_pixels=30,
        pickable=True,
        auto_highlight=True,
        opacity=0.8,
    )
    
    # Create view state
    view_state = pdk.ViewState(
        latitude=20,
        longitude=0,
        zoom=2,
        pitch=0,
    )
    
    # Create deck - using Carto basemap (no API key required)
    deck = pdk.Deck(
        layers=[layer],
        initial_view_state=view_state,
        tooltip={
            'html': '<b>{name}</b><br/>Population: {population}<br/>Country: {country}<br/>Category: {category}',
            'style': {
                'backgroundColor': 'steelblue',
                'color': 'white',
                'fontSize': '12px',
                'padding': '10px'
            }
        },
        map_style='https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json',
    )
    
    output_path = output_dir / 'day17-demographic-map-pydeck.html'
    deck.to_html(str(output_path), open_browser=False)
    
    # Add legend to HTML
    with open(output_path, 'r', encoding='utf-8') as f:
        html_content = f.read()
    
    legend_html = '''
<div style="position: fixed; bottom: 20px; right: 20px; width: 200px; 
            background-color: rgba(255,255,255,0.9); border: 2px solid #333; z-index: 9999; 
            font-size: 12px; padding: 15px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.3);
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif;">
    <b style="font-size: 14px;">City Population</b><br><br>
    <span style="display:inline-block; width:12px; height:12px; background:#e74c3c; border-radius:50%; margin-right:8px;"></span> Megacity (&gt;10M)<br>
    <span style="display:inline-block; width:12px; height:12px; background:#f39c12; border-radius:50%; margin-right:8px;"></span> Large City (1-10M)<br>
    <span style="display:inline-block; width:12px; height:12px; background:#3498db; border-radius:50%; margin-right:8px;"></span> Medium City (100k-1M)<br>
    <span style="display:inline-block; width:12px; height:12px; background:#95a5a6; border-radius:50%; margin-right:8px;"></span> Small City (&lt;100k)<br>
    <br><small>Data: Natural Earth · 7,334 cities</small>
</div>
'''
    
    if '</body>' in html_content:
        html_content = html_content.replace('</body>', legend_html + '</body>')
    
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html_content)
    
    print(f"✓ Saved demographic map to {output_path}")
    return viz_data


def create_density_heatmap_pydeck(viz_data, output_dir):
    """Create the density heatmap with PyDeck H3HexagonLayer."""
    print("\nCreating density heatmap (PyDeck H3HexagonLayer)...")
    
    hex_resolution = 4
    
    def lat_lon_to_h3(lat, lon):
        try:
            return h3.latlng_to_cell(lat, lon, hex_resolution)
        except:
            return None
    
    viz_data['h3_id'] = viz_data.apply(
        lambda row: lat_lon_to_h3(row['latitude'], row['longitude']), 
        axis=1
    )
    
    # Aggregate by hexagon
    hex_agg = viz_data.groupby('h3_id').agg({
        'population': 'sum',
        'latitude': 'mean',
        'longitude': 'mean',
        'name': 'count'
    }).reset_index()
    hex_agg.columns = ['h3_id', 'total_pop', 'center_lat', 'center_lon', 'num_cities']
    hex_agg = hex_agg.dropna(subset=['h3_id'])
    hex_agg = hex_agg.sort_values('total_pop', ascending=False)
    
    print(f"✓ Aggregated data into {len(hex_agg)} H3 hexagons")
    
    # Normalize population for color mapping (log scale)
    hex_agg['log_pop'] = np.log1p(hex_agg['total_pop'])
    p5 = hex_agg['log_pop'].quantile(0.05)
    p95 = hex_agg['log_pop'].quantile(0.95)
    hex_agg['pop_normalized'] = ((hex_agg['log_pop'] - p5) / (p95 - p5)).clip(0, 1)
    
    # Create color (blue to red gradient)
    def get_color(norm_val):
        # Blue (low) to Red (high)
        r = int(norm_val * 231 + (1 - norm_val) * 52)
        g = int(norm_val * 76 + (1 - norm_val) * 152)
        b = int(norm_val * 60 + (1 - norm_val) * 219)
        return [r, g, b, 180]
    
    hex_agg['color'] = hex_agg['pop_normalized'].apply(get_color)
    
    # Create PyDeck H3HexagonLayer
    layer = pdk.Layer(
        'H3HexagonLayer',
        data=hex_agg,
        get_hexagon='h3_id',
        get_fill_color='color',
        extruded=False,
        pickable=True,
        auto_highlight=True,
        opacity=0.7,
    )
    
    # Create view state
    view_state = pdk.ViewState(
        latitude=20,
        longitude=0,
        zoom=2,
        pitch=0,
    )
    
    # Create deck - using Carto basemap (no API key required)
    deck = pdk.Deck(
        layers=[layer],
        initial_view_state=view_state,
        tooltip={
            'html': '<b>Population: {total_pop}</b><br/>Cities: {num_cities}',
            'style': {
                'backgroundColor': 'steelblue',
                'color': 'white',
                'fontSize': '12px',
                'padding': '10px'
            }
        },
        map_style='https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json',
    )
    
    output_path = output_dir / 'day17-density-heatmap-pydeck.html'
    deck.to_html(str(output_path), open_browser=False)
    
    # Add legend to HTML
    with open(output_path, 'r', encoding='utf-8') as f:
        html_content = f.read()
    
    legend_html = '''
<div style="position: fixed; bottom: 20px; right: 20px; width: 240px; 
            background-color: rgba(255,255,255,0.9); border: 2px solid #333; z-index: 9999; 
            font-size: 12px; padding: 15px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.3);
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif;">
    <b style="font-size: 14px;">Population Density</b><br><br>
    <div style="height: 20px; width: 100%; background: linear-gradient(to right, #3498db, #9b59b6, #e74c3c); 
        border: 1px solid #999; margin: 10px 0; border-radius: 3px;"></div>
    <div style="display: flex; justify-content: space-between; font-size: 10px; color: #666;">
        <span>Low</span>
        <span>High</span>
    </div>
    <br><small>H3 Resolution 4 (~6,000 km² per cell)<br>Data: Natural Earth</small>
</div>
'''
    
    if '</body>' in html_content:
        html_content = html_content.replace('</body>', legend_html + '</body>')
    
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html_content)
    
    print(f"✓ Saved density heatmap to {output_path}")


def print_statistics(con):
    """Print summary statistics."""
    print("\n" + "="*70)
    print("GLOBAL URBAN POPULATION ANALYSIS")
    print("="*70)
    
    global_stats = con.execute("""
    SELECT 
        COUNT(*) as total_places,
        SUM(population) as total_urban_pop,
        AVG(population) as avg_city_pop,
        MIN(population) as min_pop,
        MAX(population) as max_pop
    FROM places
    WHERE population > 0
    """).fetchdf()
    
    print(f"Total places:        {global_stats['total_places'].iloc[0]:,}")
    print(f"Total urban pop:     {global_stats['total_urban_pop'].iloc[0]:,.0f}")
    print(f"Average city pop:    {global_stats['avg_city_pop'].iloc[0]:,.0f}")
    print(f"Min population:      {global_stats['min_pop'].iloc[0]:,.0f}")
    print(f"Max population:      {global_stats['max_pop'].iloc[0]:,.0f}")


def main():
    """Main entry point."""
    print("="*70)
    print("Day 17: PyDeck + DuckDB Spatial Visualization")
    print("Generating standalone HTML maps...")
    print("="*70)
    
    output_dir = setup_output_dir()
    con = initialize_duckdb()
    
    # Load and prepare data
    gdf_places = load_populated_places()
    places_df = prepare_places_data(gdf_places)
    con = create_duckdb_table(con, places_df)
    
    # Get visualization data
    viz_data = get_visualization_data(con)
    
    # Create maps
    viz_data = create_demographic_map_pydeck(viz_data, output_dir)
    create_density_heatmap_pydeck(viz_data, output_dir)
    
    # Print statistics
    print_statistics(con)
    
    print("\n" + "="*70)
    print("✓ Day 17 PyDeck map generation complete!")
    print("="*70)
    print(f"\nOutput files:")
    print(f"  1. {output_dir / 'day17-demographic-map-pydeck.html'}")
    print(f"  2. {output_dir / 'day17-density-heatmap-pydeck.html'}")
    print("\nNote: These files are standalone and work without Jupyter!")


if __name__ == '__main__':
    main()

