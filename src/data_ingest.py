# Core imports for this module
import os
import pathlib as pl
import re
import time
import json
from functools import lru_cache, reduce
from time import perf_counter
import yaml
from datetime import datetime, timedelta
import logging
import glob
import codecs
import csv
from urllib.parse import urlparse

# Google Cloud imports for this module
from google.oauth2 import service_account
from google.auth.transport.requests import Request
from google.cloud import storage

# Third party imports for this module
import geopandas as gpd
import pandas as pd
import requests
from zipfile import ZipFile
import pyarrow.feather as feather
from typing import List, Dict, Optional, Union
import numpy as np

# Defining Custom Types
PathLike = Union[str, bytes, os.PathLike]
MainLogger = logging.getLogger(__name__)

# Config
CWD = os.getcwd()
with open(os.path.join(CWD, "config.yaml")) as yamlfile:
    config = yaml.load(yamlfile, Loader=yaml.FullLoader)
    module = os.path.basename(__file__)
    print(f"Config loaded in {module}")
DATA_DIR = config["data_dir"]
CLOUD_LOCAL = config["cloud_local"]

class GCPBucket:
    """
    This class sets up an instance of a GCP storage client with the right credentials.

    The methods either download a file from the bucket or generate a signed url for a file.
    """
    def __init__(self):
        self.credentials = service_account.Credentials.from_service_account_file(glob.glob('secrets/*.json')[0])
        self.client = storage.Client(credentials=self.credentials)
        self.bucket_name = '11-2-1-all-data'
        self.bucket = self.client.bucket(self.bucket_name)


    def download_file(self, file_name, destination_file_name):
        """Downloads a blob from the bucket."""

        blob = self.bucket.blob(file_name)

        # Create the folder (if it doesn't exist)
        folder_path = os.path.dirname(destination_file_name)
        make_non_existent_folder(folder_path)

        blob.download_to_filename(destination_file_name)

        print(
            f"Blob {self.client} downloaded to {destination_file_name}."
            )

    def generate_signed_url(self, object_name):
        """ This will generate a signed URL that is valid for 5 minutes.

        The URL should be able to be used by our data ingest functions
            to download any file."""
        expiration = datetime.utcnow() + timedelta(hours=6)
        url = self.bucket.blob(object_name).generate_signed_url(
            expiration,
            method='GET',
            credentials=self.credentials,
        )
        return url

    def get_file_list(self):
        """This will return a list of all the files in the bucket, as "blobs"."""

        files = self.bucket.list_blobs()

        return files

    def get_file_names(self):
        """Prints and returns a list of all the file names in the bucket.

        Returns:
            List: List of file names in the bucket.
        """

        files = self.bucket.list_blobs()
        file_names = [file.name for file in files]

        print(f"Found {len(file_names)} files in the bucket.")

        #for file in file_names:
            #print(file)

        return file_names


class _LazyBucket:
    """Creates the GCPBucket on first use, so local runs need no GCP credentials.

    The original bucket (11-2-1-all-data) no longer exists; local mode with
    data from scripts/fetch_data.py is the supported way to run.
    """
    _real = None

    def __getattr__(self, name):
        if CLOUD_LOCAL != "cloud":
            raise RuntimeError(
                "Tried to use the GCP bucket with cloud_local != 'cloud'. "
                "A required file is missing from ./data: run scripts/fetch_data.py "
                "and see data_sources.md.")
        if _LazyBucket._real is None:
            _LazyBucket._real = GCPBucket()
        return getattr(_LazyBucket._real, name)


bucket = _LazyBucket()

def path_or_url(file_path):
    """Function to read data depending on config if cloud or local.

    Args:
        file_path (str): File path you want to read
    
    Returns:
        file_path or url depending if cloud or local
    """
    if CLOUD_LOCAL == "cloud":
        url = bucket.generate_signed_url(file_path)
        return url
    elif CLOUD_LOCAL == "local":
        return file_path
    else:
        MainLogger.error("Cloud or local configuration is incorrect")
        raise ImportError
    
def download_shp_data(file_path_to_get):
    """This function downloads data from the cloud so we can process shapefiles.

    Args:
        file_path_to_get (str): the filepath/folder we want to download data from
    
    Returns:
        None, it will download the data locally. 
    """
    if CLOUD_LOCAL=="cloud":
        lst = bucket.get_file_names()
        file_paths = [x for x in lst if str(file_path_to_get) in x]
        for file in file_paths:
            bucket.download_file(file, os.path.join(file))
    else:
        pass

def make_non_existent_folder(folder_path: pl.Path) -> None:
    """Creates a folder if it doesn't exist."""
    # Check if folder_path is str
    if isinstance(folder_path, str):
        folder_path = pl.Path(folder_path)
    
    if not folder_path.exists():
        MainLogger.info(f"Folder {folder_path} does not exist. Creating it now.")
        folder_path.mkdir(parents=True)
        # Add a .gitkeep file to the folder so it gets pushed to GitHub
        (folder_path / ".gitkeep").touch()
    return None

def feath_to_df(file_nm: str, feather_path: PathLike) -> pd.DataFrame:
    """Feather reading function used by the any_to_pd function.

    Args:
        file_nm (str): the name of the file without extension.
        feather_path (PathLike): the path/to/the/featherfile.

    Returns:
        pd.DataFrame: Pandas dataframe read from the persistent feather file.
    """
    print(f"Reading {file_nm}.feather from {feather_path}.")
    # check if supplied path is a directory or a file
    if os.path.isdir(feather_path):
        # if directory then append the file name
        feather_path = os.path.join(feather_path, f"{file_nm}.feather")
    # Time the read
    tic = perf_counter()
    pd_df = pd.read_feather(feather_path)
    toc = perf_counter()
    print(f"""Time taken for {file_nm}.feather
          reading is {toc - tic:.2f} seconds""")
    return pd_df


def csv_to_df(
        file_nm: str,
        csv_path: PathLike,
        dtypes: Optional[Dict],
        persistent_exists=True,
        zip_url=None) -> pd.DataFrame:
    """Creates pandas DataFrame from csv; optionally using datatypes &
    selected columns.

    Sub func of both any_to_pd and _import_extract_delete_zip.

    Args:
        file_nm (str): The name of the source csv without the extension.
            e.g. "stops", not "stops.csv".
        csv_path (PathLike): The path/to/csv_file on local machine.
        dtypes (Optional[Dict]): Datatypes of columns in the csv.
            Helps optimise import.
        persistent_exists (bool, optional): Boolean supplied by the
            _persistent_exists function. Defaults to True.
        zip_url (str, optional): URL for the zip resource if it is to be
            downloaded. Defaults to None.

    Returns:
        pd.DataFrame
    """
    print(f"Reading {file_nm}.csv from {csv_path}.")
    if dtypes:
        cols = list(dtypes.keys())
        tic = perf_counter()
        
        pd_df = pd.read_csv(csv_path, usecols=cols,
                            dtype=dtypes, encoding_errors="ignore")
        toc = perf_counter()
        print(f"Time taken for csv reading is {toc - tic:.2f} seconds")
    else:
        pd_df = pd.read_csv(csv_path)
    # Calling the pd_to_feather function to make a persistent feather file
    # for faster retrieval
    pd_to_feather(pd_df, csv_path)
    return pd_df


def import_extract_delete_zip(file_nm: str, zip_path: PathLike,
                               persistent_exists=True,
                               zip_url=None,
                               *cols,
                               **dtypes) -> pd.DataFrame:
    """Downloads and opens zip file, extracts contents, deletes zip.

    Subfunc of any_to_pd.

    Args:
        file_nm (str): The name of the target csv within the zip.
        zip_path (PathLike): the path/to/zip_file on local machine
        persistent_exists (bool, optional): Boolean supplied by the
            _persistent_exists function. Defaults to True.
        zip_url (str, optional): URL for the zip resource if it is to be
            downloaded. Defaults to None.

    Returns:
        pd.DataFrame: dataframe of the data from the CSV
    """
    if not persistent_exists:
        # checking if a persistent zip exists to save downloading
        grab_zip(file_nm, zip_url, zip_path)

    csv_nm = file_nm + ".csv"
    csv_path = _make_data_path("data", csv_nm)
    extract_zip(file_nm, csv_nm, zip_path, csv_path)
    delete_junk(file_nm, zip_path)
    pd_df = csv_to_df(file_nm, csv_path, dtypes)
    return pd_df


ZIP_DOWNLOAD_ATTEMPTS = 3
ZIP_RETRY_BACKOFF_SECONDS = 10
# (connect, read) timeouts in seconds, so a stalled connection fails and can be retried
ZIP_DOWNLOAD_TIMEOUT = (30, 120)


class IncompleteDownload(Exception):
    """Raised when the body received is shorter than the Content-Length promised."""


def _is_retryable(err: BaseException) -> bool:
    """Connection faults, timeouts, short bodies and 5xx statuses are retried.
    Other HTTP errors (4xx) and malformed requests (bad URL or header) are not:
    the request itself is wrong, so a retry would fail the same way.
    """
    if isinstance(err, IncompleteDownload):
        return True
    if isinstance(err, requests.HTTPError):
        return err.response is not None and err.response.status_code >= 500
    permanent = (
        requests.exceptions.InvalidURL,
        requests.exceptions.MissingSchema,
        requests.exceptions.InvalidSchema,
        requests.exceptions.InvalidHeader,
    )
    if isinstance(err, permanent):
        return False
    return isinstance(err, requests.RequestException)


def _remove_part(part_path: str):
    """Delete a .part file. A failure is reported but must not hide the error being handled."""
    try:
        os.remove(part_path)
    except FileNotFoundError:
        pass
    except OSError as err:
        print(f"Could not remove {part_path}: {err}")


def _stream_to_part(zip_link, part_path: PathLike):
    """Make one download attempt, streaming the body into part_path.

    Raises requests.HTTPError for an error status, and IncompleteDownload
    if the bytes on the wire differ from the Content-Length header.
    """
    # Stream to disk in chunks: the zip can be larger than available memory
    with requests.get(zip_link, stream=True, timeout=ZIP_DOWNLOAD_TIMEOUT) as r:
        r.raise_for_status()
        expected = r.headers.get("Content-Length")
        encoding = r.headers.get("Content-Encoding", "identity").strip().lower()
        received = 0
        with open(part_path, 'wb') as output_file:
            for chunk in r.iter_content(chunk_size=1024 * 1024):
                output_file.write(chunk)
                received += len(chunk)
        # Content-Length counts the encoded (wire) bytes, while iter_content yields decoded
        # bytes. Compare wire bytes when urllib3 reports them. Otherwise only compare decoded
        # bytes for unencoded bodies, and skip the check for encoded ones.
        try:
            wire = r.raw.tell()
        except (AttributeError, OSError):
            wire = None
    if expected is None:
        return
    if wire is not None:
        counted = wire
    elif encoding in ("", "identity"):
        counted = received
    else:
        return
    if counted != int(expected):
        raise IncompleteDownload(
            f"received {counted} bytes, Content-Length promised {expected}")


def grab_zip(file_nm: str, zip_link, zip_path: PathLike):
    """Used by _import_extract_delete_zip function to download
    a zip file from the URI specified in the the zip_link
    parameter.

    Each attempt streams to `<zip_path>.part`, which is renamed to
    zip_path only once the download is complete. A failed attempt is
    retried after a backoff, up to ZIP_DOWNLOAD_ATTEMPTS in total. The
    last failure is raised, and an existing zip_path is left alone.

    Args:
        file_nm (str): the name of the file without extension.
        zip_link (str): URI to the zip to be downloaded.
        zip_path (PathLike): path/to/the/write/directory, e.g. '/data/'.
    """
    # Grab the zipfile from URI
    print(f"Downloading {file_nm} from {zip_link}")
    part_path = f"{zip_path}.part"
    for attempt in range(1, ZIP_DOWNLOAD_ATTEMPTS + 1):
        try:
            _stream_to_part(zip_link, part_path)
            print(f"Saving {file_nm} to {zip_path}")
            os.replace(part_path, zip_path)
            return
        except BaseException as err:
            _remove_part(part_path)
            if not _is_retryable(err) or attempt == ZIP_DOWNLOAD_ATTEMPTS:
                raise
            print(f"Attempt {attempt} to download {file_nm} failed: {err}. Retrying")
            time.sleep(ZIP_RETRY_BACKOFF_SECONDS * attempt)


def extract_zip(
        file_nm: str,
        csv_nm: str,
        zip_path: PathLike,
        csv_path: PathLike):
    """Used by _import_extract_delete_zip function to extract
    the needed csv dataset from the locally stored zip file.

    Args:
        file_nm (str): the name of the file without extension.
        csv_nm (str): the name of the csv file that is
            expected inside the zip file.
        zip_path (PathLike): path/to/local/zip/file.zip.
        csv_path (PathLike): The path where the csv should be
            written to, e.g. /data/.
    """
    # Open the zip file and extract
    with ZipFile(zip_path, 'r') as zip:
        print(f"Extracting {csv_nm} from {zip_path}")
        try:
            _ = zip.extract(csv_nm, csv_path)
        except BaseException:
            csv_nm


def delete_junk(file_nm: str, zip_path: PathLike):
    """Used by _import_extract_delete_zip function to delete the
    zip file after it was downloaded and the needed data extracted
    it.

    Args:
        file_nm (str): the name of the file without extension.
        zip_path (PathLike): path/to/local/zip/file.zip that is to deleted.
    """
    # Delete the zipfile as it's uneeded now
    print(f"Deleting {file_nm} from {zip_path}")
    os.remove(zip_path)


@lru_cache
def _make_data_path(*data_dir_files: str) -> PathLike:
    """Makes a relative path pointing to the data directory.

    This was created to avoid repeated using
    os.path.join(somepath, somefile) all over the script.

    Args:
        data_dir_files (str): folder name(s) (e.g. name(s) of the
            data directory) and name of the file to build a path to

    Returns:
        PathLike: a combination of the data directory and the
            filename, suitable for the operating system. Note: PathLike
            has been defined as a custom data type in this script.
    """
    data_path = os.path.join(*data_dir_files)
    return data_path


@lru_cache
def persistent_exists(persistent_path):
    """Checks if a persistent file or directory already exists or not.

    Args:
        persistent_path (PathLike): path to check.

    Returns:
        bool: True if a persistent file or directory already exists.
    """
    # Change directory into project root
    os.chdir(CWD)

    if os.path.exists(persistent_path):
        print(f"{persistent_path} already exists")
        return True
    else:
        print(f"{persistent_path} does not exist")
        return False


def pd_to_feather(pd_df: pd.DataFrame, current_file_path: PathLike):
    """Used by the any_to_pd function to writes a Pandas dataframe
    to feather for quick reading and retrieval later.

    This function returns nothing because it simply writes to disk.

    Args:
        pd_df (pd.DataFrame): a pandas dataframe to be converted
        current_file_path (PathLike): The path/to/current_file
            on local machine.
    """
    feather_path = os.path.splitext(current_file_path)[0] + '.feather'

    # TODO: this function should make use of _persistent_existsD
    if not os.path.isfile(feather_path):
        print(f"Writing Pandas dataframe to feather at {feather_path}")
        feather.write_feather(pd_df, feather_path)
    print("Feather already exists")


def get_and_save_geo_dataset(url, localpath, filename):
    """Fetches a geodataset in json format from a web resource and
    saves it to the local data/ directory and returns the json
    as a dict into memory.

    Args:
        filename (str): the name of file as it should be saved locally.
        url (str): URL of the web resource where json file is hosted.
        localpath (str): path to folder where json is to be saved locally.

    Returns:
        dict
    """
    file = requests.get(url).json()
    full_path = os.path.join(localpath, filename)
    with open(full_path, 'w') as dset:
        json.dump(file, dset)
    return file


def geo_df_from_geospatialfile(path_to_file, crs='epsg:27700'):
    """Function to create a Geo-dataframe from a geospatial
    (geojson, shp) file. The process goes via Pandas.s

    Args:
        path_to_file (str): path to the geojson, shp and other
            geospatial data files.

    Returns:
        Geopandas Dataframe
    """
    geo_df = gpd.read_file(path_to_file)
    if geo_df.crs is None:
        geo_df.crs = 'epsg:27700'
    elif geo_df.crs != crs:
        geo_df = geo_df.to_crs('epsg:27700')
    return geo_df


def capture_region(file_nm: str):
    """Extracts the region name from the ONS population estimate excel files.

    Args:
        file_nm (str): Full name of the regional population Excel file.

    Returns:
        str: The name of the region that the file covers
    """
    patt = re.compile("^(.*estimates[-]?)(?P<region>.*)(\.xls)")
    region = re.search(patt, file_nm).group("region")
    region = region.replace("-", " ").capitalize()
    return region


def get_whole_nation_pop_df(pop_files, pop_year):
    """Gets the population data for all regions in the country and
    puts them into one dataframe.

    Args:
        pop_files (list): Population data to be unioned.
        pop_year (str): The year of population estimation data to process.

    Returns:
        pd.DataFrame: Dataframe of population data for all regions
            in the country
    """
    # Remove gitkeep file from list of pop files
    pop_files = [f for f in pop_files if f != '.gitkeep']
    # Dict of region:file_name. Capture the region name from the filename
    region_dict = {capture_region(file): file for file in pop_files}
    # make a df of each region then concat
    national_pop_feather_path = os.path.join(
        DATA_DIR, f"whole_nation_{pop_year}.feather")
    if not os.path.exists(national_pop_feather_path):
        print(f"No national_pop_feather found for {pop_year}")
        print(f"Rebuilding population file. This will take a while!")
        region_dfs_dict = {}
        for region in region_dict:
            print(f"Reading {region} Excel file")
            xls_path = region_dict[region]
        # Read Excel file as object
            xlFile = pd.ExcelFile(xls_path)
        # Access sheets in Excel file
            total_cols = ["OA11CD",
                    "All Ages"].append(config["age_lst"])
            total_pop = pd.read_excel(
                xlFile, f"Mid-{pop_year} Persons", header=4, usecols=total_cols)
            males_pop = pd.read_excel(
                xlFile,
                f"Mid-{pop_year} Males",
                header=4,
                usecols=[
                    "OA11CD",
                    "All Ages"])
            fem_pop = pd.read_excel(
                xlFile,
                f"Mid-{pop_year} Females",
                header=4,
                usecols=[
                    "OA11CD",
                    "All Ages"])
        # Rename the "All Ages" columns appropriately before concating
            total_pop.rename(columns={"All Ages": "pop_count"}, inplace=True)
            males_pop.rename(columns={"All Ages": "males_pop"}, inplace=True)
            fem_pop.rename(columns={"All Ages": "fem_pop"}, inplace=True)
        # Merge the data from different sheets
            dfs_to_merge = [total_pop, males_pop, fem_pop]
            df_final = reduce(lambda left, right: pd.merge(
                left, right, on='OA11CD'), dfs_to_merge)
        # Store merged df in dict under region name
            region_dfs_dict[region] = df_final
    # Concat all regions into national pop df
        whole_nation_pop_df = pd.concat(region_dfs_dict.values())
    # Create the pop_year column to show which year the data is from
        whole_nation_pop_df["pop_year"] = pop_year
    # Change all column names to str
        whole_nation_pop_df.columns = whole_nation_pop_df.columns.astype(str)
    # Write df out to feather for quicker reading
        print("Writing whole_nation_pop_df.feather")
        whole_nation_pop_df.reset_index().to_feather(national_pop_feather_path)
    else:
        # if it exists, read from a feather for quicker data retreval
        print(f"Reading whole_nation_pop_df from {national_pop_feather_path}")
        whole_nation_pop_df = pd.read_feather(national_pop_feather_path)
    # Temporary TODO: remove this line
        whole_nation_pop_df.rename(
            columns={"total_pop": "pop_count"}, inplace=True)
    return whole_nation_pop_df


def get_shp_abs_path(dir):
    """Passed a directory into the function and returns the absolute path
    of where the shp file is within that directory.

    Args:
        dir (PathLike): /path/to/directory/of/shape_files.

    Returns:
        str: the absolute path of the .shp file within a directory.
    """
    files = os.listdir(dir)
    shp_files = [file for file in files if file.endswith(".shp")]
    # Add warning if there isn't a shp file in the directory
    if len(shp_files) == 0:
        raise ValueError(f"No .shp file in directory {dir}")
    shp_file = shp_files[0]

    absolute_path = os.path.join(dir, shp_file)

    return absolute_path


def get_abspath_or_list_files(dir, list_or_abs, extension):
    """Takes a directory as str and returns the absolute path of
    output area csv file.

    Args:
        dir (str): Path created with os.path.join.
        list_or_abs (str): either "list" or "abs" to return either
            a list of paths/urls or a single path/url
        extension (str): a file extension, e.g. "csv" to search for
            files of that type in the specified directory

    Returns:
        Union [str, List]: Absolute path or list of the paths of file of the
            the given extension in the directory provided.
    """
    make_non_existent_folder(dir)
    files = os.listdir(dir)
    csv_files = [file for file in files if file.endswith(f".{extension}")]
    if csv_files:
        if list_or_abs == "list":
            list_of_paths = [os.path.join(dir, csv_file)
                             for csv_file in csv_files]
            return list_of_paths
        elif list_or_abs == "abs":
            csv_file = csv_files[0]
            absolute_path = os.path.join(dir, csv_file)
            return absolute_path
    elif CLOUD_LOCAL != "cloud":
        raise FileNotFoundError(
            f"No .{extension} files in {dir}. Run scripts/fetch_data.py "
            "and see data_sources.md.")
    else:
        blob_list = list(bucket.bucket.list_blobs(prefix=dir))
        csv_files = [file for file in blob_list if file.name.endswith(f".{extension}")]
        if list_or_abs == "list":
            list_of_urls = [path_or_url(csv_file.name) for csv_file in csv_files]
            return list_of_urls
        elif list_or_abs == "abs":
            csv_file = csv_files[0].name
            absolute_path = path_or_url(csv_file)
            return absolute_path
       

  

    


def _get_stops_from_api(url, file_name):
    """Gets stops data from the NaPTAN API.

    Sub function of `get_stops_file`.

    Args:
        url (str): the URL of the API endpoint.
        file_name (str): Name of the file, including extension
            to be written out containing the stops data.
    """
    # requests page
    r = requests.get(url)

    # gets content and then writes to csv
    url_content = r.content
    
    # if the folder doesn't exist create it
    folder_path = os.path.dirname(file_name)
    if not persistent_exists(folder_path):
        make_non_existent_folder(folder_path)
    
    # write out the file
    csv_file = open(file_name, 'wb')
    csv_file.write(url_content)
    csv_file.close()


def _get_latest_stop_file_date(dir):
    """Gets the date of the latest stop dataset.

    Args:
        dir (str): directory containing stop files.

    Returns:
        str: the date (YYYYMMDD) of the latest stop dataset.
    """
    # get's a list of files from the directory
    file_list = os.listdir(dir)

    # make sure only gets csv's
    file_list_csv = [file for file in file_list if file.endswith(".csv")]

    # files are in the format stops_YYYYMMDD
    p = re.compile(r'\d+')

    # attempts to extracts all the dates
    dates = [p.findall(i)[0] for i in file_list_csv]

    # convert to integers and get latest date
    dates_int = [int(date) for date in dates]
    dates_int.sort(reverse=True)
    latest = dates_int[0]

    return latest


def save_latest_stops_as_feather(file_name):
    """Saves the latest stop file as a feather file into
    the data folder.

    Args:
        file_name (str): file path for latest stop file.
    """
    # read in csv
    file = pd.read_csv(file_name,
                       usecols=config["naptan_types"].keys(),
                       dtype=config["naptan_types"])

    # get output path
    output_path = os.path.join(os.getcwd(),
                               "data",
                               "stops",
                               "Stops.feather")
    # output to feather
    file.to_feather(output_path)

    return output_path


def dl_stops_make_df(today, url):
    """Downloads the latest data from api, saves as csv & feather, returns df

    Args:
        today (str): todays date
        url (str): API URL

    Returns:
        pd.DataFrame: df of latest stops data
    """
    csv_path = os.path.join(os.getcwd(),
                            "data",
                            "stops",
                            f"stops_{today}.csv")
    # Save latest data as csv
    _get_stops_from_api(url, csv_path)
    # Save as feather
    feather_path = save_latest_stops_as_feather(csv_path)
    # Load feather as pd df
    stops_df = pd.read_feather(feather_path)
    return stops_df


def get_stops_file(url, dir):
    """Gets the latest stop dataset.

    If the latest stop df from the api is older then 28 days
    then function grabs a new version of file from API and
    saves this as a feather file.

    If the latest stop df from the api is less then 28 days old
    then just grabs the feather file.

    Args:
        url (str): NAPTAN API url.
        dir (str): directory where the stop data is stored.

    Returns:
        pd.DataFrame
    """

    # gets todays date and latest date of stops df
    today = int(datetime.now().strftime('%Y%m%d'))

    # gets feather stop path (dir is relative to the working directory unless absolute)
    feather_path = os.path.join(os.getcwd(), dir, "Stops.feather")
    default_dir = os.path.join(os.getcwd(), "data", "stops")
    if os.path.normpath(os.path.dirname(feather_path)) != os.path.normpath(default_dir):
        # A fixed stops snapshot (e.g. the 2011 NPTDR NaPTAN): read it, never download
        if not os.path.exists(feather_path):
            raise FileNotFoundError(f"Stops file not found: {feather_path}")
        return pd.read_feather(feather_path)
    # Check that the feather exists
    if not persistent_exists(feather_path):
        print(f"Downloading stops file from {url}")
        stops_df = dl_stops_make_df(today, url)
    else:  # does exist
        latest_date = _get_latest_stop_file_date(dir)
        if today - latest_date < 28:
            stops_df = pd.read_feather(feather_path)
        else:
            stops_df = dl_stops_make_df(today, url)

    return stops_df


_CSV_ENCODINGS = ("utf-8", "ISO-8859-1")


def _table_extension(path):
    """Returns the lower-case extension of a path or signed URL.

    Args:
        path (str): a local path or a URL.

    Returns:
        str: the extension including the dot, e.g. ".xlsx".
    """
    return os.path.splitext(urlparse(str(path)).path)[1].lower()


def _detect_csv_encoding(path):
    """Finds the first of the supported encodings that decodes a whole file.

    The file is streamed in chunks, so large files are not loaded.

    Args:
        path (str): path to a local CSV file.

    Returns:
        str: "utf-8" if the whole file decodes as UTF-8, else "ISO-8859-1".
    """
    decoder = codecs.getincrementaldecoder("utf-8")()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                decoder.decode(chunk)
            decoder.decode(b"", final=True)
    except UnicodeDecodeError:
        return "ISO-8859-1"
    return "utf-8"


def _excel_sheet_names(path, extension):
    """Gets the sheet names of a workbook without loading its cells.

    Args:
        path (str): path to the workbook.
        extension (str): ".xlsx" or ".xls".

    Returns:
        list: the sheet names in workbook order.
    """
    if extension == ".xlsx":
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True)
        try:
            return list(wb.sheetnames)
        finally:
            wb.close()
    import xlrd
    wb = xlrd.open_workbook(path, on_demand=True)
    try:
        return list(wb.sheet_names())
    finally:
        wb.release_resources()


def read_table(path, sheet=None, skiprows=None, header=0, usecols=None,
               dtype=None, thousands=',', na_values=None, skipfooter=0):
    """Reads a table from a CSV or Excel file, chosen by file extension.

    Supports .csv, .xlsx (openpyxl) and .xls (xlrd). Only the requested
    sheet of a workbook is read. "-" is not treated as missing.

    Args:
        path (str): path (or URL for CSV) of the file.
        sheet (str or int, optional): sheet name or 0-based index. Required
            when a workbook has more than one sheet. Ignored for CSV.
        skiprows (int or list-like, optional): rows to skip at the start.
        header (int): row (after skiprows) holding the column names.
        usecols (list-like, optional): columns to read.
        dtype (dict or type, optional): column dtypes.
        thousands (str): thousands separator to parse as numbers.
        na_values (list-like, optional): extra strings to treat as NaN.
        skipfooter (int): number of footer rows to drop.

    Raises:
        ValueError: for an unknown extension, or a multi-sheet workbook with
            no sheet given (the message lists the sheet names).

    Returns:
        pd.DataFrame: the table.
    """
    extension = _table_extension(path)
    if extension == ".csv":
        last_error = None
        for encoding in _CSV_ENCODINGS:
            try:
                return pd.read_csv(path, skiprows=skiprows, header=header,
                                   usecols=usecols, dtype=dtype,
                                   thousands=thousands, na_values=na_values,
                                   skipfooter=skipfooter, encoding=encoding,
                                   engine="python" if skipfooter else None)
            except UnicodeDecodeError as err:
                last_error = err
        raise last_error
    if extension in (".xlsx", ".xls"):
        if sheet is None:
            names = _excel_sheet_names(path, extension)
            if len(names) != 1:
                raise ValueError(
                    f"{path} has {len(names)} sheets; pass sheet= one of "
                    f"{names}")
            sheet = 0
        engine = "openpyxl" if extension == ".xlsx" else "xlrd"
        return pd.read_excel(path, sheet_name=sheet, skiprows=skiprows,
                             header=header, usecols=usecols, dtype=dtype,
                             thousands=thousands, na_values=na_values,
                             skipfooter=skipfooter, engine=engine)
    raise ValueError(
        f"Unsupported file extension '{extension}' for {path}; "
        "expected .csv, .xlsx or .xls")


def _iter_rows(path, sheet):
    """Lazily yields the rows of a CSV or Excel sheet as lists of cells.

    Args:
        path (str): path to the file.
        sheet (str or int or None): sheet name or index (Excel only).

    Yields:
        list: the cells of each row in turn.
    """
    extension = _table_extension(path)
    if extension == ".csv":
        with open(path, newline="", encoding=_detect_csv_encoding(path)) as f:
            yield from csv.reader(f)
        return
    if extension == ".xlsx":
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True)
        try:
            if sheet is None:
                if len(wb.sheetnames) != 1:
                    raise ValueError(
                        f"{path} has {len(wb.sheetnames)} sheets; pass sheet= "
                        f"one of {list(wb.sheetnames)}")
                ws = wb.worksheets[0]
            else:
                ws = wb.worksheets[sheet] if isinstance(sheet, int) else wb[sheet]
            for row in ws.iter_rows(values_only=True):
                yield list(row)
        finally:
            wb.close()
        return
    if extension == ".xls":
        import xlrd
        wb = xlrd.open_workbook(path, on_demand=True)
        try:
            if sheet is None:
                if wb.nsheets != 1:
                    raise ValueError(
                        f"{path} has {wb.nsheets} sheets; pass sheet= one of "
                        f"{wb.sheet_names()}")
                ws = wb.sheet_by_index(0)
            elif isinstance(sheet, int):
                ws = wb.sheet_by_index(sheet)
            else:
                ws = wb.sheet_by_name(sheet)
            for i in range(ws.nrows):
                yield ws.row_values(i)
        finally:
            wb.release_resources()
        return
    raise ValueError(f"Unsupported file extension '{extension}' for {path}")


def find_header_row(path, sheet, first_col_label):
    """Finds the 0-based row of a table header below title or note lines.

    Rows are read lazily, so large files are not loaded. The result can be
    passed to read_table as skiprows.

    Args:
        path (str): path to a .csv, .xlsx or .xls file.
        sheet (str or int or None): sheet to search (None for CSV or a
            single-sheet workbook).
        first_col_label (str): text of the header's first cell. An empty
            string matches the first row whose first cell is empty and which
            has at least one other non-empty cell.

    Raises:
        ValueError: if no row matches.

    Returns:
        int: the 0-based index of the header row.
    """
    def _clean(cell):
        return "" if cell is None else str(cell).strip()

    wanted = first_col_label.strip()
    for i, row in enumerate(_iter_rows(path, sheet)):
        cells = [_clean(c) for c in row]
        if not cells:
            continue
        if wanted == "":
            if cells[0] == "" and any(cells[1:]):
                return i
        elif cells[0] == wanted:
            return i
    raise ValueError(
        f"No row with first cell '{first_col_label}' found in {path}")


def input_spec(config, key):
    """Gets the file path and reader options of a named input from config.

    Args:
        config (dict): the loaded config.yaml, with an ``inputs`` block.
        key (str): the input name, e.g. "ni_age".

    Raises:
        KeyError: if the key is not in ``config["inputs"]``.

    Returns:
        tuple: (path, kwargs) where kwargs holds any of sheet, skiprows and
            skipfooter set for the input, ready to pass to a reader.
    """
    inputs = config.get("inputs") or {}
    if key not in inputs:
        raise KeyError(f"Input '{key}' is not defined in config 'inputs'")
    spec = dict(inputs[key])
    path = spec.pop("path")
    kwargs = {k: spec[k] for k in ("sheet", "skiprows", "skipfooter")
              if spec.get(k) is not None}
    return path, kwargs


def _dash_to_zero_int(series):
    """Converts a column with "-" for nil counts into integers.

    Args:
        series (pd.Series): a column of numbers and/or "-" strings.

    Returns:
        pd.Series: the column as integers with "-" as 0.
    """
    cleaned = series.replace("-", 0)
    if cleaned.dtype == object:
        cleaned = cleaned.astype(str).str.replace(",", "", regex=False)
    return pd.to_numeric(cleaned).astype(int)


def read_usual_pop_scotland(path: str, **table_kwargs):
    """Reads the usual population Scotland.

    This reads in the file containing all the
    output areas in scotland with their corresponding
    population number.

    Args:
        path (str): the path where the file exists
        **table_kwargs: read_table options (e.g. skiprows, skipfooter) that
            override the NRS defaults of 4 and 4.

    Returns:
        pd.DataFrame the usual population dataframe
    """
    # reads in data and crops of header and footer
    opts = {"skiprows": 4, "skipfooter": 4, **table_kwargs}
    df = read_table(path_or_url(path), **opts)
    df = df.set_index(df.columns[0])

    # only want OA so drop Scotland
    df_oa_only = df.drop(index=['Scotland'])

    # only use columns that we need
    essential_cols = ["All people", "Males", "Females"]
    df_essential_cols = df_oa_only[essential_cols].copy()

    # "-" means none; ensure integer dtypes
    for col in essential_cols:
        df_essential_cols[col] = _dash_to_zero_int(df_essential_cols[col])

    return df_essential_cols


def read_urb_rur_class_scotland(urb_rur_path, **table_kwargs):
    """Reads the urb/rural classification for Scotland.

    This reads in the file containing all the urban/rural class
    Then applies a mapping based on if living in a settlement >10,000
    then urban, else rural.

    Args:
        path (str): the path where the file exists

    Returns:
        pd.DataFrame: the classfication dataframe
    """
    urb_rur = read_table(path_or_url(urb_rur_path),
                         **{"usecols": ["OA2011", "UR6_2013_2014"],
                            **table_kwargs})

    urb_rur["urb_rur_class"] = np.where(
        (urb_rur["UR6_2013_2014"] == 1) | (
            urb_rur["UR6_2013_2014"] == 2), "urban", "rural")

    return urb_rur

def read_urb_rur_ni(urb_rur_path, **table_kwargs):
    """
    Reads small areas as urban or rural for Northern Ireland.
    Urban is classified as living in a settlement >10,000, and rural is classified
    as <10,000.
    Args:
        path (str): the path where the file exists

    Returns:
        pd.DataFrame: the urban rural classification dataframe
    """
    urb_rur = read_table(path_or_url(urb_rur_path),
                         **{"skiprows": 3, **table_kwargs})
    urb_rur = urb_rur[['SA2011_Code', 'Settlement Classification Band']]

    # split classification bands into urban and rural
    urb_list = ['A', 'B', 'C', 'D']
    rural_list = ['E', 'F', 'G', 'H']
    urb_rur.loc[urb_rur['Settlement Classification Band'].isin(urb_list), 'urb_rur_class'] = 'urban'
    urb_rur.loc[urb_rur['Settlement Classification Band'].isin(rural_list), 'urb_rur_class'] = 'rural'

    return urb_rur

def best_before(path, number_of_days):
    """
    Checks whether a path has been modified within a period of days.

    Args:
        path (str): the path to check
        number_of_days (int): number of days previous to check for
            modifications

    Returns:
        Bool: True if path has not been modified within the number of days
            specified

    """
    todays_date = datetime.today()
    last_modified_date = datetime.fromtimestamp(os.path.getmtime(path))
    days_since_last_modification = (todays_date - last_modified_date).days

    if days_since_last_modification > number_of_days:
        expired = True
    else:
        expired = False

    return expired


def read_scottish_age(path, **table_kwargs):
    """
    Reads in the scottish age information

    Args:
        path (str): the path of the file
        **table_kwargs: read_table options overriding the NRS defaults
            (skiprows=4, skipfooter=4).

    Returns:
        pd.DataFrame: the age table, one row per output area

    """
    # read in scottish file, cropping the 4 footer lines
    opts = {"skiprows": 4, "skipfooter": 4, **table_kwargs}
    age_scotland_df = read_table(path_or_url(path), **opts)

    # dropping first row as this is the whole of scotland
    age_scotland_df = age_scotland_df.iloc[1:, :]

    # "-" means none; ensure integer dtypes for the counts
    for col in age_scotland_df.columns[1:]:
        age_scotland_df[col] = _dash_to_zero_int(age_scotland_df[col])
    age_scotland_df = age_scotland_df.reset_index()

    return age_scotland_df


def read_nrs_mid2011(path, **table_kwargs):
    """Reads the NRS mid-year estimates workbook, Persons in 2011, per council area.

    Args:
        path (str): the path of the workbook.
        **table_kwargs: read_table options overriding sheet="Table 1",
            skiprows=4.

    Returns:
        pd.DataFrame: columns "code" (the workbook's council area code) and
            "total" (all ages), one row per council; Scotland is dropped.
    """
    opts = {"sheet": "Table 1", "skiprows": 4, **table_kwargs}
    df = read_table(path_or_url(path), **opts)
    df = df[(df["Year"].astype(int) == 2011) & (df["Sex"] == "Persons")
            & (df["Area code"] != "S92000003")]
    df = df.rename(columns={"Area code": "code", "All Ages": "total"})
    return df[["code", "total"]].reset_index(drop=True)


def read_ni_age_df(path, **table_kwargs):
    """
    Reads in the nothern ireland age information

    Args:
        path (str): the path of the file
        **table_kwargs: read_table options overriding sheet="SA", skiprows=5.

    Returns:
        pd.DataFrame the age_df dataframe
    """
    # read in age df
    opts = {"sheet": "SA", "skiprows": 5, **table_kwargs}
    age_df = read_table(path_or_url(path), **opts)
    age_df = age_df.set_index("SA Code")
    # replace col names from string e.g "Age 82"
    # to just the number 82
    for col in age_df.columns:
        if bool(re.search(r"\d", col)):
            number = re.findall(r"[0-9]{1,3}", col)[0]
            age_df.rename(columns={col: number}, inplace=True)

    return age_df

def _rename_disability_cols(df):
    """Renames disability columns to disab_ltd_lot/little and disab_not_ltd.

    Args:
        df (pd.DataFrame): table with census disability category columns.

    Raises:
        ValueError: if a category column is missing.

    Returns:
        pd.DataFrame: the OA11CD column plus three integer count columns.
    """
    patterns = {"disab_ltd_lot": "limited a lot",
                "disab_ltd_little": "limited a little",
                "disab_not_ltd": "not limited"}
    out = df[["OA11CD"]].copy()
    for new, pattern in patterns.items():
        matches = [c for c in df.columns if str(c).endswith(pattern)]
        if len(matches) != 1:
            raise ValueError(f"Expected one disability column ending "
                             f"'{pattern}', found {matches}")
        out[new] = _dash_to_zero_int(df[matches[0]])
    return out.reset_index(drop=True)


def read_disability_scotland(path, **table_kwargs):
    """Reads the Scotland QS303 disability table (NRS standard CSV).

    Args:
        path (str): the path of the file.
        **table_kwargs: read_table options overriding skiprows=4,
            skipfooter=4.

    Returns:
        pd.DataFrame: OA11CD plus integer columns disab_ltd_lot,
            disab_ltd_little and disab_not_ltd ("-" read as 0).
    """
    opts = {"skiprows": 4, "skipfooter": 4, **table_kwargs}
    df = read_table(path_or_url(path), **opts)
    df = df.rename(columns={df.columns[0]: "OA11CD"})
    df = df[df["OA11CD"] != "Scotland"]
    return _rename_disability_cols(df)


def read_disability_ni(path, sheet="SA", **table_kwargs):
    """Reads the Northern Ireland QS303 disability table (NISRA workbook).

    Args:
        path (str): the path of the workbook.
        sheet (str): the sheet to read, small areas by default.
        **table_kwargs: read_table options overriding skiprows=5.

    Returns:
        pd.DataFrame: OA11CD plus integer columns disab_ltd_lot,
            disab_ltd_little and disab_not_ltd.
    """
    opts = {"skiprows": 5, **table_kwargs}
    df = read_table(path_or_url(path), sheet=sheet, **opts)
    if "SA Code" not in df.columns:
        raise ValueError(f"No 'SA Code' column in sheet '{sheet}' of {path}")
    df = df.rename(columns={"SA Code": "OA11CD"})
    return _rename_disability_cols(df)


def read_ni_usual_pop(path, **table_kwargs):
    """Reads the NI KS101NI usual resident population (NISRA workbook).

    Args:
        path (str): the path of the workbook.
        **table_kwargs: read_table options, normally sheet="SA" and
            skiprows=4 from config.

    Returns:
        pd.DataFrame: columns "SA Code", "All usual residents", "Males" and
            "Females" as numbers.
    """
    df = read_table(path_or_url(path), **table_kwargs)
    df = df.rename(columns={"Usual residents: Males": "Males",
                            "Usual residents: Females": "Females"})
    cols = ["SA Code", "All usual residents", "Males", "Females"]
    df = df[cols].copy()
    for col in cols[1:]:
        numeric = pd.to_numeric(df[col], errors="coerce")
        bad = df[col][numeric.isna()]
        if len(bad):
            raise ValueError(f"{len(bad)} cells in {col!r} of {path} are not numeric (or are "
                             f"empty), e.g. {bad.head(5).tolist()}")
        df[col] = numeric
    return df


def read_ni_population_estimates(path, year, **table_kwargs):
    """Reads NI small area mid-year estimates from the SAPE "Flat" sheet.

    Args:
        path (str): the path of the workbook.
        year (int or str): the estimate year to select.
        **table_kwargs: read_table options, normally sheet="Flat".

    Returns:
        pd.DataFrame: columns "Area_Code" and the year as a string (e.g.
            "2011"), holding the mid-year estimate for that year.
    """
    df = read_table(path_or_url(path), **table_kwargs)
    df = df[df["Year"].astype(int) == int(year)]
    df = df[["Area_Code", "MYE"]].rename(columns={"MYE": str(year)})
    return df.reset_index(drop=True)


def read_ni_oa_to_sa(path, **table_kwargs):
    """Reads the 2011 small area to 2001 output area lookup (SA2011 sheet).

    Each small area is matched to its first 2001 output area, so there is
    exactly one row per small area and merging on SA2011 keeps population
    totals unchanged.

    Args:
        path (str): the path of the lookup workbook.
        **table_kwargs: read_table options, normally sheet="SA2011".

    Returns:
        pd.DataFrame: columns "SA2011" and "COA2001_1" (the small area's
            first 2001 OA code), one row per small area.

    Raises:
        ValueError: if a small area appears more than once.
    """
    df = read_table(path_or_url(path), usecols=["SA2011", "COA2001_1"],
                    **table_kwargs)
    if not df["SA2011"].is_unique:
        raise ValueError("NI OA to SA lookup has duplicate SA2011 codes; "
                         "expected one row per small area (SA2011 sheet)")
    return df


def read_ni_sa_to_lgd(path, **table_kwargs):
    """Reads the NI 2011 small area to local government district lookup.

    Args:
        path (str): the path of the 11DC lookup workbook (.xls).
        **table_kwargs: read_table options, normally the SA2011_2_LGD2014
            sheet.

    Returns:
        pd.DataFrame: columns "SA2011", "LGD2014" and "LGD2014NAME".
    """
    return read_table(path_or_url(path), **table_kwargs)


def read_file_if_exists(file_path, read_func):
    """Checks if a file exists and reads it if it does 
        using a function supplied. 
        
    Args:
        file_path (str): A path to a file created by os.path.join
        read_func (func): A function to read the file.

    Raises:
        FileNotFoundError: _description_

    Returns:
        _type_: _description_
    """
    if persistent_exists(file_path):
        return read_func(file_path)
    else:
        raise FileNotFoundError(f"File not found: {file_path}. Run preprocessing first.")
