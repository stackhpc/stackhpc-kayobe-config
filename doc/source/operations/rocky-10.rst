.. _upgrading-to-rocky-10:

=====================
Upgrading to Rocky 10
=====================

Overview
========
This document describes how to migrate systems to Rocky Linux 10, which is a prerequisite
for upgrading to OpenStack release 2026.1 (Gazpacho).

Pre-migration testing
=====================
It is recommended to run a baseline set of tests to check the cloud is in a good state before
beginning migrations:

#. :doc:`tempest`.
#. Check OpenSearch logs
#. Check Prometheus alerts
#. Check Azimuth operation status, if applicable

Update Configuration
====================
Merge in the latest ``stackhpc-kayobe-config`` - ``stackhpc/2025.1`` branch by
:ref:`updating your base configuration <updating-configuration>`.

Activate your environment then update Kayobe:

.. code-block:: console

   source env-vars.sh
   pip install --force-reinstall -r $KAYOBE_CONFIG_PATH/../../requirements.txt

Then upgrade the control environment:

.. code-block:: console

   kayobe control host upgrade

Deploy latest Rocky 9 images
============================
Before beginning the migration make sure you deploy the latest Rocky 9 container images.

Sync the latest Rocky 9 container images:

.. code-block:: console

    kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/pulp/pulp-container-sync.yml

.. code-block:: console

    kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/pulp/pulp-container-publish.yml

Then pull the images to hosts and deploy:

.. code-block:: console

   kayobe overcloud container image pull

.. code-block:: console

    kayobe overcloud service deploy

Enable Rocky 10
===============
Update your environment's ``globals.yml``:

.. code-block:: yaml

    os_distribution: "rocky"
    os_release: "10"

To enable syncing of valkey container images for the required redis to valkey migration,
update your environment's ``kolla.yml``:

.. code-block:: diff

    -kolla_enable_redis: true
    +kolla_enable_valkey: true

Sync new Release Train artifacts
================================
Rocky 10 StackHPC Release Train content should now be synced to the local Pulp server. This includes new
host packages and container images.

To sync host packages:

.. code-block:: console

    kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/pulp/pulp-repo-sync.yml

.. code-block:: console

    kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/pulp/pulp-repo-publish.yml

Once the host package content has been tested in a staging environment, it can be promoted to production:

.. code-block:: console

    kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/pulp/pulp-repo-promote-production.yml

To sync container images:

.. code-block:: console

    kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/pulp/pulp-container-sync.yml

.. code-block:: console

    kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/pulp/pulp-container-publish.yml

Valkey migration
================
Before beginning upgrades the redis service must be migrated to valkey.

Update your ``kolla/passwords.yml`` file to contain an entry for ``valkey_master_password``. For the
migration this must match your existing ``redis_master_password``.

Pull in the new valkey containers:

.. code-block:: console

    kayobe overcloud container image pull --kolla-tag valkey

Perform the migration:

.. code-block:: console

    kayobe kolla ansible run migrate-valkey

Check Opensearch logs and prometheus alerts for any ongoing warnings/alerts.

Build locally customised container images
=========================================
.. note::

    The container images provided by StackHPC's *Release Train* are suitable for most deployments, in
    which case this step can be skipped.

In some cases it may be necessary to build some or all images locally to apply customisations. In order
to do this it is necessary to set ``stackhpc_pulp_sync_for_local_container_build`` to ``true`` before
syncing container images.

To build the overcloud images locally and push them to the local Pulp server:

.. code-block:: console

    kayobe overcloud container image build --push

It is possible to build a specific set of images by supplying one or more image name regular expressions:

.. code-block:: console

    kayobe overcloud container image build --push ironic- nova-api

Prepare host images
=========================================

Pull latest images from Release Train
-------------------------------------
If hosts are provsioned using Bifrost, Rocky 10 host images will need to be downloaded to the seed before hosts
can be provisioned:

.. code-block:: console

   kayobe seed service deploy --tags kolla-bifrost --kolla-tags bifrost

Build locally customised host images
------------------------------------
.. note::

    The host images provided by StackHPC's *Release Train* are suitable for most deployments, in
    which case this step can be skipped.

For some deployments it may be necessary to build custom host images. To enable this ensure
``overcloud_dib_build_host_images`` is set to ``true``.

To build the host images locally:

.. code-block:: console

   kayobe overcloud host image build

Potential Issues
================
* Rocky 10 has a maximum interface name length of 15 characters; depending on device names and the VLAN ID it
  is possible for this to be exceeded. Work is in progress to add a pre-check to stop deployment if interface
  names exceed this limit. Systemd link files are a potential option for implementing custom interface naming.
* Once a controller starts migration, RabbitMQ on other nodes can start raising errors about
  missing cluster fanouts which doesn't resolve once the migration is complete, this can be fixed
  post-migration by resetting RabbitMQ:

  .. code-block:: console

    kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/fixes/rabbitmq-reset.yml

* If you store container volumes on a separate local disk which persists between host provisions, some services may fail to deploy
  on the new host due to finding the existing container volume and not completing bootstrap steps, in particular clustered services
  like OVN, RabbitMQ, and Valkey. If this occurs, remove the local docker volumes for the failing service and run service deployment
  again.

Controllers
===========
Controllers should be migrated one-by-one, ideally migrating the controller with the Virtual IP (VIP) last.

Full procedure for one host
---------------------------
#. Check that the clustered control plane services (OVN NB/SB, MariaDB and
   OpenSearch) are healthy, with all controllers present in each cluster:

   .. code-block:: console

        kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/tools/check-control-plane-clusters.yml

   Do not proceed if any cluster is reported as unhealthy, as taking down
   another controller may cause a loss of quorum.

#. `Back up your database <https://docs.openstack.org/kayobe/2025.1/administration/overcloud.html#performing-database-backups>`__

   .. code-block:: console

      kayobe overcloud database backup

   The completed backup will normally be stored on the first controller in the controllers group, identify this and ensure backups
   are moved off the controller before migrating it.

#. If the controller is running Ceph services:

   .. caution::

      If the controller is acting as the ceph bootstrap host (it's the first host in the ``mons`` group), additional steps are
      required to use an alternative host to bootstrap, familiarise yourself with the steps for migrating the bootstrap host below.

   #. Place host in maintenance mode:

      .. code-block:: console

        kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/ceph/ceph-enter-maintenance.yml --limit <host>

   #. Check nothing is running on the host, from a cephadm shell:

      .. code-block:: console

        ceph orch ps <host>

#. If using OVN, you should follow the *OVN Graceful Shutdown Procedure* on each controller
   before beginning to migrate it:

   #. Exec into the OVN Northbound container, ``ovn_nb_db`` on at least the controller to
      be removed and one other:

      .. code-block:: console

        sudo docker exec -it ovn_nb_db bash

   #. Check the status of the cluster on these controllers:

      .. code-block:: console

        ovs-appctl -t /var/run/ovn/ovnnb_db.ctl cluster/status OVN_Northbound

      At this point all controllers should be present in the cluster.

   #. On the controller to be removed, leave the cluster:

      .. code-block:: console

        ovs-appctl -t /var/run/ovn/ovnnb_db.ctl cluster/leave OVN_Northbound

   #. Check the cluster state again from another controller:

      .. code-block:: console

        ovs-appctl -t /var/run/ovn/ovnnb_db.ctl cluster/status OVN_Northbound

      All controllers except the one being removed should still be in the cluster.

   #. Repeat the same process for the OVN Southbound container, ``ovn_sb_db``:

      .. code-block:: console

        sudo docker exec -it ovn_sb_db bash

      .. code-block:: console

        ovs-appctl -t /var/run/ovn/ovnsb_db.ctl cluster/status OVN_Southbound

      .. code-block:: console

        ovs-appctl -t /var/run/ovn/ovnsb_db.ctl cluster/leave OVN_Southbound

#. Stop OpenStack services on the controller:

   .. code-block:: console

        kayobe overcloud service stop --yes-i-really-really-mean-it --kolla-limit <host>

#. Deprovision the controller, and reprovision it with Rocky Linux 10:

   .. code-block:: console

        kayobe overcloud deprovision --limit <host>

   .. code-block:: console

        kayobe overcloud provision --limit <host>

#. Configure the host:

   .. code-block:: console

        kayobe overcloud host configure --limit <host>

#. If the controller is running Ceph services:

   #. Deploy ``cephadm`` on the controller:

      .. code-block:: console

         kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/ceph/cephadm-deploy.yml

   #. Take the host out of maintenance mode:

      .. code-block:: console

        kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/ceph/ceph-exit-maintenance.yml --limit <host>

   #. Make sure Ceph services are back in a working condition, from a cephadm shell:

      .. code-block:: console

        ceph -s

   #. If the host has OSDs, activate them from a cephadm shell:

      .. code-block:: console

         ceph cephadm osd activate <host>

#. Deploy overcloud services, note that this should always be run against all controllers:

   .. code-block:: console

        kayobe overcloud service deploy --kolla-limit controllers

#. If using OpenBao, reset the cluster:

   .. code-block:: console

         kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/secret-store/fix-openbao-overcloud.yml

#. Check that the migrated controller has rejoined all clustered services, and
   that OpenSearch has allocated shards to it. This must pass before moving on
   to the next controller:

   .. code-block:: console

        kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/tools/check-control-plane-clusters.yml -e cluster_health_replaced_host=<host>

   If OpenSearch is still recovering shards, wait and re-run the check. If
   shard allocation is reported as restricted, re-enable it from any
   controller:

   .. code-block:: console

        curl -X PUT http://<controller-ip>:9200/_cluster/settings -H 'Content-Type: application/json' \
          -d '{"transient": {"cluster.routing.allocation.enable": null}, "persistent": {"cluster.routing.allocation.enable": null}}'

Compute
=======
Compute nodes can be migrated to Rocky Linux 10 in batches, dependent on:

* Available spare cluster capacity
* Willingness for instance reboots and downtime
* Sizes of groups of compatible hypervisors

Full procedure for a batch of hosts
-----------------------------------
#. Disable the Nova Compute service:

   .. code-block:: console

        kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/maintenance/nova-compute-disable.yml --limit <hosts>

#. Drain the hosts of VMs using live migration:

   .. code-block:: console

        kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/maintenance/nova-compute-drain.yml --limit <hosts>

#. If the hosts are running Ceph services:

   #. Place host in maintenance mode:

      .. code-block:: console

        kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/ceph/ceph-enter-maintenance.yml --limit <hosts>

   #. Check nothing is running on the host, from a cephadm shell:

      .. code-block:: console

        ceph orch ps

#. Stop OpenStack services on the hosts:

   .. code-block:: console

        kayobe overcloud service stop --yes-i-really-really-mean-it --kolla-limit <hosts>

#. Deprovision the nodes, and reprovision them with Rocky Linux 10:

   .. code-block:: console

        kayobe overcloud deprovision --limit <hosts>

   .. code-block:: console

        kayobe overcloud provision --limit <hosts>

#. Configure the hosts:

   .. code-block:: console

        kayobe overcloud host configure --limit <hosts>

#. If the hosts are running Ceph services:

   #. Deploy ``cephadm`` on the hosts:

      .. code-block:: console

         kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/ceph/cephadm-deploy.yml

   #. Take the hosts out of maintenance mode:

      .. code-block:: console

        kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/ceph/ceph-exit-maintenance.yml --limit <hosts>

   #. Make sure Ceph services are back in a working condition, from a cephadm shell:

      .. code-block:: console

        ceph -s

   #. If the host has OSDs, activate them from a cephadm shell:

      .. code-block:: console

         ceph cephadm osd activate <host>

#. Deploy overcloud services on the hosts:

   .. code-block:: console

        kayobe overcloud service deploy --kolla-limit <hosts>

#. Restore the system to full health:

   #. Wait for any alerts to resolve, or address them
   #. If any VMs were powered off, they can now be powered back on
   #. Once you're happy the hosts are operating correctly, reenable the
      compute service and move onto the next set of hosts:

      .. code-block:: console

        kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/maintenance/nova-compute-enable.yml --limit <hosts>

Storage
=======
Migrate storage hosts one-by-one, waiting for the cluster to return to a healthy state before continuing.

.. caution::

   Care should be taken before migrating the first host in the ``mons`` group (the bootstrap host), SSH keys will need to be copied
   and another host will need to be used as the bootstrap host in it's place during cephadm deployment.

Full procedure for one host
---------------------------
#. Place host in maintenance mode:

   .. code-block:: console

      kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/ceph/ceph-enter-maintenance.yml --limit <host>

#. If the host is the bootstrap host, copy ``/etc/ceph`` to the same location on another monitor host, ensuring
   file ownership and permissions are retained.

#. Check nothing is running on the host, from a cephadm shell:

   .. code-block:: console

      ceph orch ps <host>

#. Stop OpenStack services on the host:

   .. code-block:: console

      kayobe overcloud service stop --yes-i-really-really-mean-it --kolla-limit <host>

#. Deprovision the node, and reprovision it with Rocky Linux 10:

   .. code-block:: console

      kayobe overcloud deprovision --limit <host>

   .. code-block:: console

      kayobe overcloud provision --limit <host>

#. Configure the host:

   .. code-block:: console

      kayobe overcloud host configure --limit <host>

#. Deploy overcloud services on the host:

   .. code-block:: console

        kayobe overcloud service deploy --kolla-limit <host>

#. If migrating the bootstrap host, deploy ``cephadm`` on the host using the monitor host you previously copied keys to
   as the bootstrap host:

   .. code-block:: console

      kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/ceph/cephadm-deploy.yml -e cephadm_bootstrap_host=<host>

   Then copy the contents of ``/etc/ceph`` back to the bootstrap host.

#. Otherwise, deploy ``cephadm`` on the host:

   .. code-block:: console

      kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/ceph/cephadm-deploy.yml

#. Take the host out of maintenance mode:

   .. code-block:: console

    kayobe playbook run $KAYOBE_CONFIG_PATH/ansible/ceph/ceph-exit-maintenance.yml --limit <host>

#. Make sure Ceph services are back in a working condition, from a cephadm shell:

   .. code-block:: console

    ceph -s

#. If the host has OSDs, activate them from a cephadm shell:

   .. code-block:: console

    ceph cephadm osd activate <host>

Seed
====
Migrating the seed host follows a very similar process to migrating the other hosts, with the added step
of needing to backup and restore some data on the seed VM.

The data you need to backup and restore will vary depending on whether or not your seed VM uses a separate
data partition; if it does not, now would be a good opportunity to address this.

.. caution::

   The seed data partition holds data and keys which must be persisted. Ensure volumes are
   properly backed up before migrating, and then restored before services are deployed.

Potential issues
----------------
As we only backup the container data volumes, rather than the containers themselves,
`kayobe seed service upgrade` can fail as it expects a Rocky 9 bifrost container, rather than the Rocky 10 container
that the newly provisioned VM will deploy with. It may be necessary to temporarily update your configuration to
deploy a Rocky 9 container first, revert this change, then run the service upgrade to deploy the Rocky 10 container.

Full procedure for seed host migration
---------------------------------------------------------------------

On the seed
^^^^^^^^^^^

#. If it's used, stop bifrost:

   .. code-block:: console

      systemctl stop kolla-bifrost_deploy-container.service

#. Stop remaining seed services:

   .. code-block:: console

      docker stop $(docker ps -aq)

#. Backup data:

   #. If your seed has a data partition (under ``/var/lib/docker/volumes``), copy relevant container data
      into it so this data can be restored after the migration:

      #. Pulp: ``/opt/kayobe/containers/pulp``
      #. Openbao: ``/opt/kayobe/openbao``
      #. Vault: ``/opt/kayobe/vault``
      #. Squid: ``/srv/docker/squid/squid.conf``
      #. Bifrost: ``/etc/kolla/bifrost``

   #. If your seed doesn't, copy data out of the VM:

      #. Containers: ``/var/lib/docker/``
      #. Pulp: ``/opt/kayobe/containers/pulp``
      #. Openbao: ``/opt/kayobe/openbao``
      #. Vault: ``/opt/kayobe/vault``
      #. Squid: ``/srv/docker/squid/squid.conf``
      #. Bifrost: ``/etc/kolla/bifrost``

On the seed hypervisor
^^^^^^^^^^^^^^^^^^^^^^

#. Shutdown the seed VM:

   .. code-block:: console

      virsh shutdown <seed VM>

#. Take a backup of the seed VM data and/or root images in ``/var/lib/libvirt/images``

#. Deprovision the seed host:

   .. code-block:: console

      kayobe seed vm deprovision

#. If your seed VM had a data volume, restore the image in ``/var/lib/libvirt/images``, if it did not then
   now would be a good time to create one to aid future migrations and seed VM reprovisioning

#. Provision the seed host:

   .. code-block:: console

      kayobe seed vm provision

#. Configure the seed:

   .. code-block:: console

      kayobe seed host configure

#. On the seed VM, copy container data back from the data partition (or from outside the VM if your
   seed VM didn't have one)

#. Deploy and upgrade seed services:

   .. code-block:: console

      kayobe seed service upgrade

Ansible Control Host
====================
Due to the variety of approaches taken to setup control hosts, this section is left as an exercise
for the cloud operator.
