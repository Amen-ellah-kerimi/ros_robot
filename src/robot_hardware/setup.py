from glob import glob
from setuptools import find_packages, setup

package_name = 'robot_hardware'
setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Amen Ellah Kerimi',
    maintainer_email='amenellah.kerimi@fsb.ucar.tn',
    description='MCU transport and ros2_control hardware integration.',
    license='MIT',
    entry_points={'console_scripts': []},
)
