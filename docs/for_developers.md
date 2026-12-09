# For Developers

## Requirements 

A number of problems with dependencies have been experienced while developing this, so it is strongly recommended that you use a virtual environment (either conda or venv) and use the provided requirements.txt to install the needed versions of packages. 

**Note for ONS staff:** It is unlikely that you will be able to install all the needed dependencies to run this script, therefore it is recommended that your devlopment work is carried out on an off-network computer.

Before starting this process, please ensure that [Anaconda3](https://docs.anaconda.com/anaconda/install/index.html) and [Git](https://git-scm.com/book/en/v2/Getting-Started-Installing-Git) are installed. We recommend running the script using VSCode, as this is what we use in these instructions, and is downloadable [here](https://code.visualstudio.com/download).

If you are using Windows, you will have to add the conda and python path into your Windows Path environment. For guidance, follow the tutorial [here](https://www.datacamp.com/community/tutorials/installing-anaconda-windows).

## Cloning the repository
The first step is setting up your SSH key for GitHub. The process will slightly vary depending on what OS you are running from. Here are useful tutorials for [Windows 10](https://medium.com/devops-with-valentine/2021-how-to-set-up-your-ssh-key-for-github-on-windows-10-afe6e729a3c0) or [Mac and Linux](https://www.atlassian.com/git/tutorials/git-ssh).

You should now have your SSH key set up. To clone the repository, we need to first go to the project directory (where you would like it saved on your local drive).

    $ cd project-directory
Then activate use the SSH address to clone the repository 

    $ git clone SSH_address

You can then open the folder SDG_11.2.1 within VSCode using "Open Folder" in Source Control.

## Create an environment 

Virtual environments are extremely useful when working on different projects as they can be set up in a way to only have packages installed in that environment and not globally - it does not affect base Python installation in any way.

Create an environment called "SDG_11.2.1" with the version of Python that this was developed in

    conda create --name SDG_11.2.1 python=3.10

**Troubleshooting:** When creating the environment on Windows, it might fail with a HTTP error when trying to fetch package metadata. Following [these steps](https://stackoverflow.com/questions/50125472/issues-with-installing-python-libraries-on-windows-condahttperror-http-000-co/62483686#62483686) should resolve the issue.

## Activate the environment

First go to the project directory/wherever you have saved to on your local drive. On Windows this may look like:

    $ cd C:\Users\name\project-directory
    
Then activate the environment

    $ conda activate SDG_11.2.1

The above command will **not work for Windows** unless you have the Conda path linked to your Windows path environment (see [this tutorial](https://www.datacamp.com/community/tutorials/installing-anaconda-windows)).

If you do not have the Conda path linked, you can use the following for Windows:

    $ activate SDG_11.2.1


Then you should see the environment name in brackets before the prompt, similar to:

    (SDG_11.2.1) $

**Troubleshooting:** Activating the environment in the Powershell terminal does not work for Windows. Set the default terminal to Command Prompt and activate from here.

1. Press CTRL+Shift+P and search for 'Terminal: Configure Terminal Settings'.
2. Under the 'Terminal > External: Windows Exec' section enter the path to your cmd. E.g.

        C:\WINDOWS\System32\cmd.exe

Make sure you are using the correct Python interpreter by checking your Python path:

In Linux:

    $ which python

And in Windows use the following command in cmd or Anaconda prompt:

    $ where python

Which should return something like:

C:\Python36\envs\SDG_11.2.1\python.exe

Showing your are using the Python from the virtual environment, not the base installation of Python.

## Installing dependencies
First, ensure you are in the project directory

    $ cd C:\Users\name\project-directory

To install the requirements write

    conda install --file requirements.txt

This may throw an error if you do not have all the packages required

    PackageNotFoundError: The following packages are not available from current channels

If this does, write the following with the package names that the error has shown you are missing:

    pip install packagename

The script should now be set up to use.

## Setting Git configuration

To be able to contribute to the project via Git, you will need to add the email and user name associated to your account to the config file

    git config --global user.email "email"
    
    git config --global user.name "username"

## Population estimates (2011)

The 2011 population estimates are built from the archived ONS output area estimates (mid-2002 to mid-2012, one `.xls` workbook per English region and Wales). This runs locally; there is no cloud bucket.

1. Make sure the workbooks are in place. `scripts/fetch_data.py` downloads them to `data/population_estimates/2002-2012/` (see `data_sources.md` in the repository root).
2. From the repository root, run the pre-processing module:

        PYTHONPATH=src .venv/bin/python -m pre_processing.pop_estimates_pre_process

   The module loads `config.yaml` from the current directory, so it must be started from the repository root.

3. The output is `data/population_estimates/2011/pop_estimate_2011.xlsx`, with the sheets `Mid-2011 Persons`, `Mid-2011 Males` and `Mid-2011 Females`.

The run takes about 27 minutes and peaks at about 1.5 GB of memory. To cap memory on Linux, wrap it in a systemd scope:

        systemd-run --user --scope -p MemoryMax=10G -p MemorySwapMax=0 env PYTHONPATH=src .venv/bin/python -m pre_processing.pop_estimates_pre_process

The parsed sheets are cached in `data/population_estimates/2002-2012/pop_est_2002-2012.db`, keyed by file name and year, so a rerun skips the slow parsing. Delete that `.db` file to force a re-parse, for example if ONS republishes a workbook.

## England & Wales pre-processing

`pre_processing/eng_wales_pre_process.py` builds the England & Wales 2011 inputs from the files listed in `data_sources.md`. It needs `data/population_estimates/2011/pop_estimate_2011.xlsx`, so run the population estimates step above first. Importing the module has no side effects; `main()` does the work.

From the repository root:

        PYTHONPATH=src .venv/bin/python -m pre_processing.eng_wales_pre_process

It writes to `data/eng_wales_preprocessed/`:

- `ew_df.geojson`: one row per output area (OA11CD, LAD11CD, LAD11NM, population counts, 5-year age bins and 90+, disability status, urban/rural class), with centroid geometry in EPSG:27700.
- `ew_la_df.geojson`: the same at local authority level.
- `ew_disability_df.feather`: disability counts.
- `stops_geo_df.geojson`: only written when the highly-serviced stop files exist (`data/england_*_timetable/*highly_serviced_stops*`, from the timetable scripts). Otherwise a warning is logged and this file is skipped.

A real run takes about 15 minutes and peaks at about 0.9 GB. To cap memory on Linux:

        systemd-run --user --scope -p MemoryMax=10G -p MemorySwapMax=0 env PYTHONPATH=src .venv/bin/python -m pre_processing.eng_wales_pre_process

## Order to run the script
In order to generate the output data, run the scripts in the order given below from the main directory of the repository.

**time_table** directory

    SDG_bus_timetable.py
    
    SDG_train_timetable.py

**pre_processing** directory

    pop_estimates_pre_process.py (see [Population estimates (2011)](#population-estimates-2011))

    eng_wales_pre_process.py (see [England & Wales pre-processing](#england-wales-pre-processing))
   
    
After running the scripts above, we can finally run the main scripts given below (can be found in main directory of the repository)

    SDG_eng_wales.py
   
    SDG_scotland.py
   
    SDG_ni.py
     

