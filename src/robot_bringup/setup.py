from glob import glob

from setuptools import find_packages, setup

package_name = 'robot_bringup'
setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/robot_bringup/launch', glob('launch/*.py')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Amen Ellah Kerimi',
    maintainer_email='amenellah.kerimi@fsb.ucar.tn',
    description='Robot launch entry points and runtime configuration.',
    license='MIT',
    entry_points={'console_scripts': []},
)
