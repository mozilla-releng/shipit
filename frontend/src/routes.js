import lazy from './utils/lazy';

const Releases = lazy(() => import('./views/Releases'));
const NewRelease = lazy(() => import('./views/NewRelease'));
const NewXPIRelease = lazy(() => import('./views/NewXPIRelease'));
const NewMergeAutomation = lazy(() => import('./views/NewMergeAutomation'));
const ListMergeAutomation = lazy(() => import('./views/ListMergeAutomation'));

export default [
  {
    component: Releases,
    path: '/',
    exact: true,
  },
  {
    component: Releases,
    path: '/recent',
    recent: true,
  },
  {
    component: Releases,
    path: '/recentxpi',
    recent: true,
    xpi: true,
  },
  {
    component: Releases,
    path: '/xpi',
    recent: false,
    xpi: true,
  },
  {
    component: NewRelease,
    path: '/new',
    requiresAuth: true,
  },
  {
    component: NewXPIRelease,
    path: '/newxpi',
    requiresAuth: true,
  },
  {
    component: ListMergeAutomation,
    path: '/merge-automation',
  },
  {
    component: NewMergeAutomation,
    path: '/merge-automation/new',
    requiresAuth: true,
  },
];
