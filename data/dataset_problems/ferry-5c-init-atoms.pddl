;;; Ferry problem

(define (problem ferry-5c)
(:domain ferry)

(:objects 
c0 c1 c2 c3 c4 - car
          p0 p1 p2 p3 p4 - port)

(:init
    (empty)
    (at c0 p0)
    (at c0 p1)
    (at c0 p2)
    (at c0 p3)
    (at c0 p4)
    (at c1 p0)
    (at c1 p1)
    (at c1 p2)
    (at c1 p3)
    (at c1 p4)
    (at c2 p0)
    (at c2 p1)
    (at c2 p2)
    (at c2 p3)
    (at c2 p4)
    (at c3 p0)
    (at c3 p1)
    (at c3 p2)
    (at c3 p3)
    (at c3 p4)
    (at c4 p0)
    (at c4 p1)
    (at c4 p2)
    (at c4 p3)
    (at c4 p4)
    (at-ferry p0)
    (at-ferry p1)
    (at-ferry p2)
    (at-ferry p3)
    (at-ferry p4)
)

(:goal
    (and)
)
)
