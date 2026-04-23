;;; Ferry problem

(define (problem ferry-9c-plan-init-state-100-31)
(:domain ferry)

(:objects 
c0 c1 c2 c3 c4 c5 c6 c7 c8 - car
          p0 p1 p2 p3 p4 p5 p6 p7 - port)

(:init
    (empty)
    (at c0 p3)
    (at c1 p6)
    (at c2 p3)
    (at c3 p0)
    (at c4 p4)
    (at c5 p3)
    (at c6 p6)
    (at c7 p2)
    (at c8 p6)
    (at-ferry p0)
)

(:goal
    (and
        (at c0 p0)
        (at c1 p1)
        (at c2 p4)
        (at c3 p7)
        (at c4 p0)
        (at c5 p0)
        (at c6 p2)
        (at c7 p3)
        (at c8 p4)
    )
)
)
